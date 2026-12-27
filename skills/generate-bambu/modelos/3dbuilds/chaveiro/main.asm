partdown 3
assembly "Chaveiro" {
  use base = part("base.part")
  use nome = part("nome.part")
  frame zero = place(origin: [0, 0, 0], z: [0, 0, 1])
  joint junta_base = fixed(zero, base.origem, same_way: true)
  joint junta_nome = fixed(zero, nome.origem, same_way: true)
}
