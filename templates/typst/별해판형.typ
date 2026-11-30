#import "판형.typ": mobile, serif, sans, ink, quiet, rule, accent-color
#let copper = rgb("#70442A")
#let pale-copper = rgb("#D6C2AF")
#let solution-pin(id, part) = context metadata((
  method: id, part: part, page: here().page(), y: here().position().y / 1pt,
))
#let method-index(base, methods) = block(width: 100%, above: 2mm, below: 3mm, sticky: true)[
  #metadata(base)#label(base)#solution-pin(base, "base")
  #for (i, pair) in methods.enumerate() {
    let dest = pair.at(0)
    link(label(dest), block(width: 100%, breakable: false,
      inset: (x: 2mm, y: if mobile {2.2mm} else {1.5mm}), above: 0pt, below: 0pt,
      stroke: (bottom: .4pt + pale-copper))[
      #solution-pin(dest, "jump")
      #grid(columns: (auto, 1fr, auto), gutter: 2mm, align: horizon,
        text(font: sans, size: 8.4pt, weight: "bold", fill: copper)[다른 풀이#if methods.len()>1 { [ #(i+1)] }],
        text(font: sans, size: if mobile {9.3pt} else {9.7pt}, fill: ink, pair.at(1)),
        text(font: sans, size: 8.5pt, fill: copper)[#if mobile {[↓]} else {context [#counter(page).at(label(dest)).first()쪽 →]}])
    ])
  }
]
#let method-block(
  id,
  base,
  area,
  ordinal,
  count,
  title,
  steps,
  tail,
  spread-ids: (),
  separate-tail-ids: (),
  across-column-ids: (),
) = {
  let header = block(width: 100%, breakable: false, above: 0pt, below: 3.6mm,
    inset: (top: 2.6mm), stroke: (top: .8pt + pale-copper))[
    #metadata(id)#label(id)#solution-pin(id, "heading")
    #text(font: sans, size: if mobile {8.3pt} else {8.7pt}, weight: "bold", fill: copper)[
      #area #h(1.1mm)·#h(1.1mm) 다른 풀이#if count > 1 { [ #ordinal] }]
    #v(1.5mm)
    #{
      show regex("[가-힣]+"): word => box(word)
      text(font: sans, size: if mobile {12pt} else {13pt}, weight: "bold", fill: ink, title)
    }
  ]
  let part(pair, i) = block(width: 100%, above: 0pt, below: 0pt, breakable: false)[
    #metadata(id+"-s"+str(i))#label(id+"-s"+str(i))
    #if not mobile and i > 1 { context {
      if here().page() != counter(page).at(label(id+"-s"+str(i - 1))).first() {
        block(below: 1.8mm)[#text(font: sans, size: 8.2pt, fill: copper)[#area · 다른 풀이#if count>1 { [ #ordinal] } (계속)]]
      }
    } }
    #if pair.at(0) != [] {
      block(below: 1.9mm, sticky: true)[
        #text(font: sans, size: if mobile {9.1pt} else {9.7pt}, weight: "bold", fill: quiet, pair.at(0))]
    }
    #solution-pin(id, "step-"+str(i))
    #set par(leading: if mobile {.8em} else {.76em}, spacing: .74em, first-line-indent: 0pt)
    #pair.at(1)
  ]
  let back = block(width: 100%, above: 2.6mm, below: 1.6mm)[
    #align(right)[#text(font: sans, size: 8.3pt, fill: quiet)[#link(label(base))[↑ 기본 풀이로 돌아가기]]]
    #solution-pin(id, "end")
  ]
  let first = [#header#part(steps.first(), 1)]
  let others = []
  for (i, pair) in steps.slice(1).enumerate() {
    others += [#v(4mm, weak: true)#part(pair,i+2)]
  }
  let text-body = [#first#others#back]
  layout(region => {
    let spread = id in spread-ids
    let separate-tail = id in separate-tail-ids
    let across-columns = spread or separate-tail or (id in across-column-ids)
    let full = if across-columns {0pt} else {measure([#text-body#tail], width: region.width).height}
    if not across-columns and (mobile or full <= 235mm or steps.len() == 1) {
      block(width: 100%, breakable: false, above: 5mm, below: 2mm)[#text-body#tail]
    } else {
      block(width: 100%, breakable: false, above: 5mm, below: 0pt, first)
      let rest = steps.slice(1)
      for (i, pair) in rest.enumerate() {
        if spread and i+2 == 3 {colbreak(weak: true)}
        v(4mm, weak: true)
        if i == rest.len()-1 {
          block(breakable: false)[#part(pair, i+2)#back#if not separate-tail { tail }]
          if separate-tail { tail }
        } else {part(pair, i+2)}
      }
      if rest.len() == 0 {back; tail}
    }
  })
}
