partdown 3
assembly "Placa com texto" {
  use base = part("base.part")
  use moldura = part("moldura.part")
  use texto = part("texto.part")
  frame zero = place(origin: [0, 0, 0], z: [0, 0, 1])
  joint junta_base = fixed(zero, base.origem, same_way: true)
  joint junta_moldura = fixed(zero, moldura.origem, same_way: true)
  joint junta_texto = fixed(zero, texto.origem, same_way: true)
}
