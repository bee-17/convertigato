"""La lista: qué espera, qué se convierte ahora y cómo terminó."""
import errno
import itertools
import logging
import queue
import threading
from dataclasses import dataclass, field
from pathlib import Path

from . import tasks

ACTIVE = ("queued", "working")


class Cancelled(Exception):
    pass


@dataclass
class Job:
    id: int
    sources: list
    title: str
    kind: str
    pages: int = None
    locked: bool = False
    size: int = 0
    status: str = "waiting"
    task: str = None
    stage: str = None  # en qué paso va una receta
    progress: float = 0.0
    error: str = None
    note: str = None
    report: dict = None
    path: str = None
    folder: str = field(default="", repr=False)
    options: dict = field(default_factory=dict, repr=False)
    stop: threading.Event = field(default_factory=threading.Event, repr=False)

    def public(self):
        shown = {name: getattr(self, name) for name in ("id", "title", "kind", "pages", "locked", "size", "status", "task", "stage", "progress", "error", "note", "report")}
        return {**shown, "count": len(self.sources), "folder": bool(self.path and not Path(self.path).suffix)}


class Queue:
    def __init__(self, on_idle=lambda done: None):
        self._jobs, self._ids, self._lock = [], itertools.count(1), threading.RLock()
        self._work, self._on_idle, self._batch = queue.Queue(), on_idle, []
        threading.Thread(target=self._loop, daemon=True).start()

    def snapshot(self):
        with self._lock:
            return [job.public() for job in self._jobs]

    def jobs(self):
        with self._lock:
            return list(self._jobs)

    def get(self, job_id):
        with self._lock:
            return next((job for job in self._jobs if job.id == job_id), None)

    def add(self, paths):
        """Agrega archivos; no repite uno que ya está esperando."""
        added = []
        for path in map(Path, paths):
            if not path.is_file():
                continue
            with self._lock:
                old = next((job for job in self._jobs if job.status == "waiting" and job.sources == [path]), None)
            if old:
                added.append(old.id)
                continue
            job = Job(next(self._ids), [path], path.name, tasks.kind(path), tasks.pages(path), tasks.locked(path), path.stat().st_size)
            with self._lock:
                self._jobs.append(job)
            added.append(job.id)
        return added

    def start(self, task, folder_for, options, ids=None):
        """Pone a trabajar lo que espera. Devuelve cuántos empiezan y cuántos no sirven para esa tarea."""
        with self._lock:
            waiting = [job for job in self._jobs if job.status == "waiting" and (ids is None or job.id in ids)]
            good = [job for job in waiting if job.kind in tasks.ACCEPTS[task]]
            skipped = len(waiting) - len(good)
            together = [job for job in good if task in ("join", "desk", "scan") or task == "recipe" and options["recipe"]["join"] or task in ("pdf", "ppt") and job.kind in tasks.IMAGES]
            if len(together) > 1:
                group = Job(next(self._ids), [source for job in together for source in job.sources], together[0].title, together[0].kind,
                            sum(job.pages or 1 for job in together), False, sum(job.size for job in together))
                self._jobs[self._jobs.index(together[0])] = group
                self._jobs = [job for job in self._jobs if job not in together]
                good[good.index(together[0])] = group
                good = [job for job in good if job not in together]
            for job in good:
                job.task, job.options, job.status, job.progress = task, dict(options), "queued", 0.0
                job.error = job.note = job.path = job.report = job.stage = None
                job.folder = str(folder_for(job.sources[0]))
                job.stop.clear()
                self._work.put(job)
        return len(good), skipped

    def move(self, job_id, by):
        with self._lock:
            waiting = [n for n, job in enumerate(self._jobs) if job.status == "waiting"]
            here = next((n for n in waiting if self._jobs[n].id == job_id), None)
            if here is None or not 0 <= waiting.index(here) + by < len(waiting):
                return
            there = waiting[waiting.index(here) + by]
            self._jobs[here], self._jobs[there] = self._jobs[there], self._jobs[here]

    def cancel(self, job_id):
        job = self.get(job_id)
        if job and job.status in ACTIVE:
            job.stop.set()

    def again(self, job_id):
        """De vuelta a la espera, para elegir otra tarea o reintentar."""
        with self._lock:
            job = self.get(job_id)
            if not job or job.status in ACTIVE + ("waiting",):
                return
            place = self._jobs.index(job)
            fresh = [Job(next(self._ids), [path], path.name, tasks.kind(path), tasks.pages(path), tasks.locked(path), path.stat().st_size)
                     for path in job.sources if path.is_file()]
            self._jobs[place:place + 1] = fresh

    def remove(self, job_id):
        with self._lock:
            self._jobs = [job for job in self._jobs if job.id != job_id or job.status in ACTIVE]

    def clear_finished(self):
        with self._lock:
            self._jobs = [job for job in self._jobs if job.status in ACTIVE + ("waiting",)]

    def close(self):
        for job in list(self._jobs):
            job.stop.set()

    def _loop(self):
        while True:
            job = self._work.get()
            self._run(job)
            self._batch.append(job)
            if self._work.empty():
                batch, self._batch = self._batch, []
                try:
                    self._on_idle(batch)
                except Exception:
                    logging.exception("Al terminar la lista")

    def _run(self, job):
        def step(done, total):
            job.progress = min(1.0, done / total)
            if job.stop.is_set():
                raise Cancelled

        try:
            step(0, 1)
            job.status = "working"
            path, job.note, job.report = tasks.run(job.task, job.sources, job.folder, {**job.options, "stage": lambda name: setattr(job, "stage", name)}, step)
            job.path, job.size, job.progress, job.status = str(path), tasks.size(path), 1.0, "done"
        except Cancelled:
            job.status = "cancelled"
        except tasks.Problem as problem:
            job.error, job.status = str(problem), "error"
        except PermissionError:
            job.error, job.status = "denied", "error"
        except Exception as error:
            logging.exception("No se pudo convertir")
            job.error = "disk" if getattr(error, "errno", None) == errno.ENOSPC else "unknown"
            job.status = "error"
        finally:
            job.options = {}  # ahí puede ir una contraseña
