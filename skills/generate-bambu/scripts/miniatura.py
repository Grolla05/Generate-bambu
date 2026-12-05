"""Miniatura da peça vista de cima, em PNG, sem dependência nenhuma.

Rasteriza os triângulos virados para cima com z-buffer (o mais alto ganha), pinta com a
cor do slot e sombreia pela inclinação, para relevo e borda aparecerem. Fundo
transparente. É o que o Bambu Studio, a lista de arquivos e o app Bambu Handy mostram
como prévia da placa. Stdlib pura (zlib + struct).
"""

import struct
import zlib

TAMANHO = 512
TAMANHO_PEQUENO = 128
MARGEM = 0.06
COR_PADRAO = "#CCCCCC"


def png(largura, altura, pixels):
    """PNG RGBA 8 bits. `pixels`: bytearray de largura × altura × 4."""
    def bloco(tipo, dados):
        corpo = tipo + dados
        return struct.pack(">I", len(dados)) + corpo + struct.pack(">I", zlib.crc32(corpo))

    linha = largura * 4
    cru = b"".join(b"\x00" + bytes(pixels[y * linha:(y + 1) * linha]) for y in range(altura))
    return (b"\x89PNG\r\n\x1a\n"
            + bloco(b"IHDR", struct.pack(">IIBBBBB", largura, altura, 8, 6, 0, 0, 0))
            + bloco(b"IDAT", zlib.compress(cru, 9))
            + bloco(b"IEND", b""))


def _rgb(cor):
    texto = (cor or COR_PADRAO).lstrip("#")
    return tuple(int(texto[i:i + 2], 16) for i in (0, 2, 4))


def vista_de_cima(slots, tamanho=TAMANHO):
    """PNG quadrado com a peça inteira vista de cima, centrada."""
    pontos = [v for s in slots for v in s["verts"]]
    if not pontos:
        raise ValueError("nenhuma malha para a miniatura")
    xs, ys, zs = zip(*pontos, strict=True)
    x0, y0, z0 = min(xs), min(ys), min(zs)
    lado = max(max(xs) - x0, max(ys) - y0) or 1.0
    altura_total = (max(zs) - z0) or 1.0
    escala = tamanho * (1 - 2 * MARGEM) / lado
    dx = (tamanho - (max(xs) - x0) * escala) / 2
    dy = (tamanho - (max(ys) - y0) * escala) / 2
    zbuf = [float("-inf")] * (tamanho * tamanho)
    pixels = bytearray(tamanho * tamanho * 4)

    for s in slots:
        r0, g0, b0 = _rgb(s.get("cor"))
        vs = [((x - x0) * escala + dx, tamanho - ((y - y0) * escala + dy), z)
              for x, y, z in s["verts"]]
        for a, b, c in s["tris"]:
            (ax, ay, az), (bx, by, bz), (cx, cy, cz) = vs[a], vs[b], vs[c]
            area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
            if area >= 0:  # y da imagem é invertido: virado para cima tem área negativa
                continue
            ux, uy, uz = (bx - ax) / escala, -(by - ay) / escala, bz - az
            vx, vy, vz = (cx - ax) / escala, -(cy - ay) / escala, cz - az
            nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            norma = (nx * nx + ny * ny + nz * nz) ** 0.5 or 1.0
            luz = 0.45 + 0.4 * (nz / norma) + 0.15 * ((az + bz + cz) / 3 - z0) / altura_total
            luz -= 0.12 * (nx / norma - ny / norma) / 2  # luz vinda de cima à esquerda
            cor = (min(255, int(r0 * luz)), min(255, int(g0 * luz)), min(255, int(b0 * luz)))
            xmin = max(0, int(min(ax, bx, cx)))
            xmax = min(tamanho - 1, int(max(ax, bx, cx)) + 1)
            ymin = max(0, int(min(ay, by, cy)))
            ymax = min(tamanho - 1, int(max(ay, by, cy)) + 1)
            for py in range(ymin, ymax + 1):
                qy = py + 0.5
                for px in range(xmin, xmax + 1):
                    qx = px + 0.5
                    w0 = ((bx - qx) * (cy - qy) - (by - qy) * (cx - qx)) / area
                    w1 = ((cx - qx) * (ay - qy) - (cy - qy) * (ax - qx)) / area
                    w2 = 1 - w0 - w1
                    if w0 < -1e-6 or w1 < -1e-6 or w2 < -1e-6:
                        continue
                    z = w0 * az + w1 * bz + w2 * cz
                    i = py * tamanho + px
                    if z > zbuf[i]:
                        zbuf[i] = z
                        pixels[4 * i:4 * i + 4] = bytes((*cor, 255))
    return png(tamanho, tamanho, pixels)


ARQUIVOS = {"Metadata/plate_1.png": TAMANHO, "Metadata/plate_1_small.png": TAMANHO_PEQUENO}


def arquivos(slots):
    """{caminho no 3MF: bytes do PNG}. A pequena é rasterizada de novo, mais nítida."""
    return {caminho: vista_de_cima(slots, tamanho) for caminho, tamanho in ARQUIVOS.items()}
