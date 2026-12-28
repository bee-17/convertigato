"""El escáner: de la foto de una hoja a una página derecha y sin sombras."""
from PIL import Image

WHOLE = [[0, 0], [1, 0], [1, 1], [0, 1]]  # arriba izquierda, arriba derecha, abajo derecha, abajo izquierda


def ordered(points):
    """Las cuatro esquinas, empezando arriba a la izquierda y en el sentido del reloj."""
    import numpy
    points = numpy.asarray(points, numpy.float32).reshape(4, 2)
    middle = points.mean(axis=0)
    points = points[numpy.argsort(numpy.arctan2(points[:, 1] - middle[1], points[:, 0] - middle[0]))]
    return numpy.roll(points, -int(points.sum(axis=1).argmin()), axis=0)


def inward(four, by):
    """Mete las esquinas un poquito, para que no asome la mesa."""
    import numpy
    moved = []
    for n in range(4):
        ahead, behind = four[(n + 1) % 4] - four[n], four[n - 1] - four[n]
        ahead, behind = ahead / numpy.linalg.norm(ahead), behind / numpy.linalg.norm(behind)
        moved.append(four[n] + (ahead + behind) * by / max(.3, abs(ahead[0] * behind[1] - ahead[1] * behind[0])))
    return numpy.float32(moved)


def corners(image):
    """Dónde está la hoja, de 0 a 1. Si no se distingue, toda la foto."""
    import cv2
    import numpy
    small = image.convert("RGB")
    small.thumbnail((640, 640))
    wide, high = small.size
    lab = cv2.cvtColor(numpy.asarray(small), cv2.COLOR_RGB2LAB)
    best, points = 0, None
    for channel in (0, 1, 2):
        soft = cv2.bilateralFilter(lab[:, :, channel], 9, 40, 9)
        tries = [(cv2.dilate(cv2.Canny(soft, low, low * 3), numpy.ones((3, 3), numpy.uint8), iterations=2), 4) for low in (15, 35)]  # el borde engordado queda por fuera
        for flip in (cv2.THRESH_BINARY, cv2.THRESH_BINARY_INV) if channel else (cv2.THRESH_BINARY,):
            plain = cv2.threshold(soft, 0, 255, flip + cv2.THRESH_OTSU)[1]
            tries.append((cv2.morphologyEx(plain, cv2.MORPH_CLOSE, numpy.ones((15, 15), numpy.uint8)), 1.5))
        for edges, extra in tries:
            for shape in sorted(cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0], key=cv2.contourArea, reverse=True)[:4]:
                hull = cv2.convexHull(shape)
                area = cv2.contourArea(hull)
                if area < .18 * wide * high:
                    break
                for loose in (.015, .03, .05):
                    four = cv2.approxPolyDP(hull, loose * cv2.arcLength(hull, True), True)
                    if len(four) == 4:
                        break
                if len(four) != 4:
                    continue
                four, inside = ordered(four), cv2.contourArea(four)
                sides = [float(numpy.linalg.norm(four[n] - four[(n + 1) % 4])) for n in range(4)]
                fit = min(area, inside) / max(area, inside)
                even = min(sides[0], sides[2]) / max(sides[0], sides[2]) * min(sides[1], sides[3]) / max(sides[1], sides[3])
                on_edge = sum(x < 3 or y < 3 or x > wide - 4 or y > high - 4 for x, y in four)
                score = inside / (wide * high) * fit ** 4 * even ** .5 * (.55 ** on_edge)
                if fit > .9 and even > .3 and score > best:
                    best, points = score, four if on_edge == 4 else inward(four, extra)
    if points is None:
        return [list(point) for point in WHOLE]
    return [[min(1, max(0, float(x) / (wide - 1))), min(1, max(0, float(y) / (high - 1)))] for x, y in points]


def proportion(four, wide, high):
    """Ancho entre alto de la hoja real, según cómo se inclina en la foto (Zhang y He, 2006). None si no se puede saber."""
    import numpy
    m1, m2, m4, m3 = (numpy.array([x - wide / 2, y - high / 2, 1]) for x, y in four)  # aquí m3 es abajo izquierda
    k2 = numpy.dot(numpy.cross(m1, m4), m3) / numpy.dot(numpy.cross(m2, m4), m3)
    k3 = numpy.dot(numpy.cross(m1, m4), m2) / numpy.dot(numpy.cross(m3, m4), m2)
    n2, n3 = k2 * m2 - m1, k3 * m3 - m1
    if abs(n2[2]) < .02 and abs(n3[2]) < .02:  # casi de frente: basta con medir los lados
        return None
    usual = (.8 * max(wide, high)) ** 2  # el lente de casi cualquier celular
    focal = -(n2[0] * n3[0] + n2[1] * n3[1]) / (n2[2] * n3[2]) if min(abs(n2[2]), abs(n3[2])) > .02 else usual
    if not .25 < focal / max(wide, high) ** 2 < 4:
        focal = usual
    lens = numpy.array([1 / focal, 1 / focal, 1])
    return float(numpy.sqrt((n2 * n2 * lens).sum() / (n3 * n3 * lens).sum()))


def flatten(image, points, look="color", turn=0, most=2600):
    """Endereza la hoja y limpia las sombras. `look`: color, gray, ink o photo (tal cual)."""
    import cv2
    import numpy
    pixels = numpy.asarray(image.convert("RGB"))
    high, wide = pixels.shape[:2]
    four = numpy.float32([[x * (wide - 1), y * (high - 1)] for x, y in points])
    across = max(numpy.linalg.norm(four[1] - four[0]), numpy.linalg.norm(four[2] - four[3]))
    down = max(numpy.linalg.norm(four[3] - four[0]), numpy.linalg.norm(four[2] - four[1]))
    shape, measured = proportion(four, wide, high), across / max(down, 1)
    if shape is None or not .7 < shape / measured < 1.43:
        shape = measured
    for paper in (210 / 297, 297 / 210):  # si casi es A4, que sea A4
        if abs(shape / paper - 1) < .07:
            shape = paper
    if shape > measured:
        across = down * shape
    else:
        down = across / shape
    scale = min(1, most / max(across, down, 1))
    size = max(16, round(across * scale)), max(16, round(down * scale))
    flat = cv2.warpPerspective(pixels, cv2.getPerspectiveTransform(four, numpy.float32([[0, 0], [size[0] - 1, 0], [size[0] - 1, size[1] - 1], [0, size[1] - 1]])), size, flags=cv2.INTER_AREA if scale < .6 else cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    if look != "photo":
        little = min(1, 700 / max(size))  # cómo sería el papel sin nada escrito
        paper = cv2.resize(flat, None, fx=little, fy=little, interpolation=cv2.INTER_AREA)
        paper = cv2.medianBlur(cv2.dilate(paper, numpy.ones((13, 13), numpy.uint8)), 41)
        paper = cv2.resize(cv2.GaussianBlur(paper, (0, 0), 9), size, interpolation=cv2.INTER_LINEAR)
        flat = cv2.divide(flat, numpy.maximum(paper, 40), scale=255)
        if look in ("gray", "ink"):
            flat = cv2.cvtColor(flat, cv2.COLOR_RGB2GRAY)
        ends = (110, 205) if look == "ink" else (28, 236)
        flat = cv2.LUT(flat, ((numpy.arange(256) - ends[0]) * 255 / (ends[1] - ends[0])).clip(0, 255).astype(numpy.uint8))
    return Image.fromarray(numpy.rot90(flat, -(turn // 90) % 4).copy())
