#import "판형.typ": sans, quiet, accent-color, tag, inline-eq-limit, inline-eq-wj

#let two-margin = (x: 13mm, top: 16mm, bottom: 16mm)
#let proof-margin = (x: 26mm, top: 17mm, bottom: 17mm)

#let items(body) = {
  set text(size: 11pt)
  set par(leading: .72em, spacing: .81em)
  show heading.where(level: 2): set text(size: 13.7pt)
  show heading.where(level: 2): set block(above: 2.5mm, below: 1.3mm)
  show regex("대입하면|따라서"): word => box(word)
  inline-eq-limit.update(55mm)
  inline-eq-wj.update(true)
  columns(2, gutter: 7mm, body)
  inline-eq-limit.update(78mm)
  inline-eq-wj.update(false)
}

#let item-break() = v(4mm, weak: true)

#let diagram(file, desc, caption, width-limit: none) = block(
  width: 100%, above: 1.8mm, below: 2mm, breakable: false,
)[
  #align(center, layout(region => image("/" + file, alt: desc, width: if width-limit == none {
    region.width
  } else { calc.min(region.width, width-limit) })))
  #align(center, text(font: sans, size: 8.2pt, fill: quiet, caption))
]

#let solution-step(n, body, title: []) = block(
  width: 100%, above: 2.8mm, below: 2.8mm, breakable: false,
)[
  #grid(columns: (5.5mm, 1fr), align: top, [#tag[#n.]], [
    #if title != [] {
      text(font: sans, size: 9.6pt, weight: "bold", fill: accent-color, title)
      parbreak()
    }
    #body
  ])
]

// Allow a turn only between two complete sentences of the same numbered step.
#let sentence-step(n, opening, rest, title: []) = {
  solution-step(n, title: title, opening)
  block(width: 100%, inset: (left: 5.5mm), breakable: false, below: 2.8mm, rest)
}
