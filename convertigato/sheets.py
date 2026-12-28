"""Las tablas de un PDF, cada una en su hoja de Excel."""
import re

import xlsxwriter

SHORT = set("y de la el en los las un una por con del al su se sin que no es ni si ya lo le más the and of to in for on is or by".split())


def number(text):
    """El número que hay en la celda, o None si conviene dejarlo como texto (códigos, teléfonos, fechas)."""
    clean = text.strip().replace("\u2212", "-")
    if re.fullmatch(r"-?(0|[1-9]\d{0,2}(,\d{3})+|[1-9]\d{0,9})(\.\d+)?", clean):
        return float(clean.replace(",", ""))
    if re.fullmatch(r"-?(0|[1-9]\d{0,2}(\.\d{3})+|[1-9]\d{0,9}),\d{1,2}", clean):  # 1.234,50
        return float(clean.replace(".", "").replace(",", "."))
    return None


def flat(text):
    """La celda en un solo renglón. En columnas angostas el PDF parte palabras largas: «administradore / s»."""
    lines = [" ".join(line.split()) for line in (text or "").splitlines()]
    whole = ""
    for line in filter(None, lines):
        before, piece = whole.rsplit(" ", 1)[-1], line.split()[0]
        alone = whole and whole in lines and before == whole or whole.endswith(" " + before) and before in lines
        cut = (alone and len(before) > 8 and before.isalpha() and piece.isalpha() and piece.islower() and len(piece) < 4 and piece not in SHORT
               and (piece not in "aeo" or not before.endswith(("a", "e", "i", "o", "u", "s", "n", "r", "l", "z", "ad", "ed", "ud"))))
        whole += line if cut or not whole else " " + line
    return whole


def tables(pdf, step=lambda done, total: None):
    """[(página, filas)]. Una tabla que sigue en la página de al lado se junta."""
    found, last = [], None
    for at, page in enumerate(pdf, 1):
        for table in page.find_tables().tables:
            rows = [[flat(cell) for cell in row] for row in table.extract()]
            rows = [row for row in rows if any(row)]
            filled = sum(bool(cell) for row in rows for cell in row)
            if len(rows) < 2 or len(rows[0]) < 2 or filled < .3 * len(rows) * len(rows[0]):
                continue
            top, bottom = table.bbox[1] / page.rect.height, table.bbox[3] / page.rect.height
            if last and last[0] == at - 1 and last[1] > .75 and top < .25 and len(found[-1][1][0]) == len(rows[0]):
                found[-1][1].extend(rows[1:] if rows[0] == found[-1][1][0] else rows)
            else:
                found.append((at, rows))
            last = at, bottom
        step(at, len(pdf) + 1)
    return found


def write(found, target, names):
    """`names`: cómo se dicen «Tabla» y «pág.»."""
    with xlsxwriter.Workbook(str(target), {"strings_to_formulas": False, "strings_to_urls": False}) as book:
        head = book.add_format({"bold": True, "bg_color": "#DDEFE6", "border": 1, "border_color": "#B9D3C6", "text_wrap": True, "valign": "top"})
        cell = book.add_format({"border": 1, "border_color": "#D5E2DB", "text_wrap": True, "valign": "top"})
        for count, (page, rows) in enumerate(found, 1):
            sheet = book.add_worksheet(f"{names[0]} {count} ({names[1]} {page})")
            for y, row in enumerate(rows):
                for x, text in enumerate(row):
                    value = number(text) if y else None
                    if value is None:
                        sheet.write_string(y, x, text, cell if y else head)
                    else:
                        sheet.write_number(y, x, value, cell)
            for x in range(len(rows[0])):
                sheet.set_column(x, x, min(50, max(9, max(len(row[x]) for row in rows) + 2)))
            sheet.freeze_panes(1, 0)
