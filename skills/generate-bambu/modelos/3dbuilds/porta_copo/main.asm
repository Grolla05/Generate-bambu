partdown 3
assembly "Porta-copo" {
  use base = part("base.part")
  use borda = part("borda.part")
  use texto = part("texto.part")
  frame zero = place(origin: [0, 0, 0], z: [0, 0, 1])
  joint junta_base = fixed(zero, base.origem, same_way: true)
  joint junta_borda = fixed(zero, borda.origem, same_way: true)
  joint junta_texto = fixed(zero, texto.origem, same_way: true)
}
