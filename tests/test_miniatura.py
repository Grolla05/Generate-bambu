"""Miniatura em PNG, sem dependência nenhuma."""

import struct
import zipfile
import zlib

import fatiar as ft
import miniatura
import projeto_bambu as pb
import pytest

_V = [(0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 0),
      (0, 0, 2), (10, 0, 2), (10, 10, 2), (0, 10, 2)]
_T = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
      (3, 7, 6), (3, 6, 2), (0, 4, 7), (0, 7, 3), (1, 2, 6), (1, 6, 5)]


def _slot(cor, x0=0.0, z0=0.0, nome="slot1"):
    return {"slot": nome, "cor": cor, "tris": _T, "corpos": [nome],
            "verts": [(x + x0, y, z + z0) for x, y, z in _V]}


def _decodificar(dados):
    """(largura, altura, pixels RGBA) conferindo assinatura e CRC de cada bloco."""
    assert dados[:8] == b"\x89PNG\r\n\x1a\n"
    pos, idat, largura = 8, b"", None
    while pos < len(dados):
        tamanho = struct.unpack(">I", dados[pos:pos + 4])[0]
        tipo, corpo = dados[pos + 4:pos + 8], dados[pos + 8:pos + 8 + tamanho]
        crc = struct.unpack(">I", dados[pos + 8 + tamanho:pos + 12 + tamanho])[0]
        assert zlib.crc32(tipo + corpo) == crc, tipo
        if tipo == b"IHDR":
            largura, altura, bits, cor = struct.unpack(">IIBB", corpo[:10])
            assert (bits, cor) == (8, 6)
        elif tipo == b"IDAT":
            idat += corpo
        pos += 12 + tamanho
    cru = zlib.decompress(idat)
    linha = largura * 4 + 1
    assert all(cru[i * linha] == 0 for i in range(altura))
    pixels = b"".join(cru[i * linha + 1:(i + 1) * linha] for i in range(altura))
    return largura, altura, pixels


def _pixel(pixels, largura, x, y):
    i = 4 * (y * largura + x)
    return tuple(pixels[i:i + 4])


def test_png_valido_com_a_cor_do_slot_e_fundo_transparente():
    largura, altura, pixels = _decodificar(miniatura.vista_de_cima([_slot("#E8B647FF")], 64))

    assert (largura, altura) == (64, 64)
    r, g, b, a = _pixel(pixels, 64, 32, 32)
    assert a == 255 and r > b and g > b  # amarelo, sombreado
    assert _pixel(pixels, 64, 0, 0)[3] == 0


def test_o_mais_alto_ganha():
    base = _slot("#0000FFFF")
    em_cima = _slot("#FF0000FF", z0=2, nome="slot2")
    em_cima["verts"] = [(x * 0.4 + 3, y * 0.4 + 3, z) for x, y, z in em_cima["verts"]]

    _, _, pixels = _decodificar(miniatura.vista_de_cima([base, em_cima], 64))

    r, _, b, _ = _pixel(pixels, 64, 32, 32)
    assert r > b


def test_sem_malha_recusa():
    with pytest.raises(ValueError):
        miniatura.vista_de_cima([{"slot": "slot1", "cor": None, "verts": [], "tris": []}])


def test_projeto_leva_miniatura_e_relacao(tmp_path):
    arquivo = tmp_path / "p.3mf"

    pb.gravar_projeto([_slot("#E8B647FF")], arquivo, {}, "p", "1", (0, 0))

    with zipfile.ZipFile(arquivo) as z:
        nomes = z.namelist()
        rels = z.read("_rels/.rels").decode()
        ajustes = z.read("Metadata/model_settings.config").decode()
        assert _decodificar(z.read("Metadata/plate_1_small.png"))[0] == 128
    assert "Metadata/plate_1.png" in nomes
    assert "relationships/metadata/thumbnail" in rels and "/3D/3dmodel.model" in rels
    assert 'key="thumbnail_file" value="Metadata/plate_1.png"' in ajustes


def test_garantir_miniatura_injeta_se_o_cli_apagou(tmp_path):
    fatiado = tmp_path / "peca.gcode.3mf"
    with zipfile.ZipFile(fatiado, "w") as z:
        z.writestr("Metadata/slice_info.config", "<config/>")
    avisos = []

    png = ft.garantir_miniatura(fatiado, [_slot("#E8B647FF")], avisos)

    assert avisos == []
    assert png.endswith("peca.png")
    with zipfile.ZipFile(fatiado) as z:
        assert {"Metadata/slice_info.config", "Metadata/plate_1.png"} <= set(z.namelist())
    assert not (tmp_path / "peca.gcode.3mf.tmp").exists()


def test_garantir_miniatura_falha_vira_aviso(tmp_path):
    avisos = []

    assert ft.garantir_miniatura(tmp_path / "nao-existe.gcode.3mf", [_slot(None)], avisos) is None
    assert avisos and "Miniatura" in avisos[0]
