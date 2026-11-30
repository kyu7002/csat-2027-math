#let mobile = sys.inputs.at("edition", default: "print") == "mobile"
#let inline-eq-limit = state("inline-eq-limit", 78mm)
#let inline-eq-wj = state("inline-eq-wj", false)
#let ink = rgb("#212C30")
#let accent-color = rgb("#175C5C")
#let warm = rgb("#8E502F")
#let quiet = rgb("#425C5B")
#let rule = rgb("#D5DFDA")
#let _parse-font-list(raw, fallback) = {
  if raw == none or raw == "" { fallback } else { raw.split(",").map(s => s.trim()).filter(s => s != "") }
}
#let sans = _parse-font-list(sys.inputs.at("sans_fonts", default: none), ("Noto Sans KR", "Noto Sans CJK KR"))
#let serif = _parse-font-list(sys.inputs.at("serif_fonts", default: none), ("Noto Serif KR", "Noto Sans KR"))

#let book(
  doc-title: "대학수학능력시험 수학 영역 — 총평과 해설",
  doc-author: "CSAT Math Open Edition",
  running-header: "대학수학능력시험",
  body,
) = {
  set document(title: doc-title, author: doc-author)
  set page(
    width: if mobile { 100mm } else { 210mm },
    height: if mobile { auto } else { 297mm },
    margin: if mobile { (left: 6.5mm, right: 6.5mm, top: 10mm, bottom: 11mm) }
      else { (left: 26mm, right: 26mm, top: 17mm, bottom: 17mm) },
    header: context {
      if counter(page).get().first() > 1 and not mobile {
        set text(font: sans, size: 8pt, fill: quiet)
        [#running-header #h(1fr) 수학 영역]
      }
    },
    footer: context {
      set text(font: sans, size: if mobile { 7pt } else { 8pt }, fill: quiet)
      [
        #line(length: 100%, stroke: 0.4pt + rule)
        #v(2pt)#link(<contents>)[목차] #h(0.9em) #link(<answers>)[정답표] #h(1fr) #counter(page).display("1")
      ]
    },
  )
  set text(costs: (runt: 800%), lang: "ko", font: serif, size: if mobile { 10.5pt } else { 11pt }, fill: ink)
  set par(linebreaks: "optimized", justify: false, leading: if mobile { 0.76em } else { 0.72em }, spacing: 0.9em)
  set table(stroke: 0.45pt + rule, inset: (x: 4pt, y: 3pt),
    fill: (x, y) => if y == 0 { rgb("#EEF4F0") })
  show regex("\\b(?:[가-힣]{1,6} )?[가-힣]+\\."): it => box(it)
  show regex("[0-9]+(?:번|문항|점|년|월|일|시|분|쪽)(?:에서|까지|부터|으로|[은는이가을를과와에])?"): it => box(it)
  show math.equation: set text(font: "New Computer Modern Math")
  show math.equation.where(block: false): eq => context {
    let boxed = if measure(eq).width <= inline-eq-limit.get() { box(eq) } else { eq }
    if inline-eq-wj.get() { [#boxed#sym.wj] } else { boxed }
  }
  show heading: set text(font: sans, fill: ink)
  show heading.where(level: 1): set text(size: if mobile { 19pt } else { 24pt }, weight: "bold")
  show heading.where(level: 2): set text(size: if mobile { 14pt } else { 16pt }, weight: "bold")
  show link: it => text(fill: accent-color, it)
  body
}

#let tag(body) = text(font: sans, size: if mobile { 8pt } else { 8.5pt }, weight: "bold", fill: accent-color, body)
#let section-title(body) = {
  v(2mm)
  line(length: 100%, stroke: 1.1pt + accent-color)
  heading(level: 1, body)
  v(1mm)
}
#let toc-line(target, body) = context {
  block(width: 100%, above: 0pt, below: 0pt, inset: (y: 2.3mm), stroke: (bottom: 0.4pt + rule))[
    #link(target)[#body #h(1fr) #text(font: sans, size: 8.5pt)[#counter(page).at(target).first()쪽]]
  ]
}
#let answer-cell(target, number, answer) = context {
  link(target)[
    #text(size: 8pt)[#(number)번] #linebreak()
    #strong(answer)
    #if not mobile {
      linebreak()
      text(font: sans, size: 7.5pt, fill: quiet)[#counter(page).at(target).first()쪽]
    }
  ]
}
#let entry-head(area, n, title, pts, level) = block(width: 100%, breakable: false, below: 2.8mm)[
  #line(length: 100%, stroke: 0.8pt + accent-color)
  #v(0.7mm)
  #tag[#area #(n)번] #h(1fr) #text(font: sans, size: 8.5pt, fill: quiet)[#(pts)점 · 난도 #level]
  #v(1.4mm)
  #heading(level: 2, outlined: true, bookmarked: true)[#title]
]
#let official-ref(key, area, n, points, form-page, pdf-url, portal-url, odd-even-note: none) = block(
  width: 100%,
  breakable: false,
  fill: rgb("#F8FAF9"),
  stroke: 0.5pt + rule,
  radius: 1.5pt,
  inset: (x: 2.6mm, y: 2mm),
  above: 1.2mm,
  below: 2.2mm,
)[
  #metadata((official_ref: key))
  #text(font: sans, size: if mobile { 8pt } else { 8.3pt }, weight: "bold", fill: quiet)[
    원문 문제 · #area #(n)번 (#(points)점)
  ] #h(1fr) #text(font: sans, size: if mobile { 7.8pt } else { 8pt }, fill: quiet)[홀수형 #(form-page)쪽]
  #v(0.8mm)
  #text(font: sans, size: if mobile { 8pt } else { 8.3pt })[
    #if pdf-url != none {
      link(pdf-url + "#page=" + str(form-page))[공식 문제지 PDF 열기 ↗]
      [ · ]
      link(portal-url)[평가원 기출 자료실 ↗]
    } else {
      link(portal-url)[공식 기출 자료실에서 원문 보기 ↗]
    }
  ]
  #if odd-even-note != none {
    v(0.6mm)
    text(font: sans, size: if mobile { 7.6pt } else { 7.9pt }, fill: warm)[#odd-even-note]
  }
]
#let answer-line(body) = block(width: 100%, fill: rgb("#EEF4F0"), inset: (x: 3mm, y: 1.8mm),
  above: 2.4mm, below: 2.7mm, breakable: false)[#tag[정답] #h(1.8mm) #text(weight: "bold", body)]
#let label-line(body) = block(above: 2.6mm, below: 1.8mm, sticky: true)[#tag(body)]
#let approach(body) = block(width: 100%, inset: (x: 2.7mm, y: 1.8mm), fill: rgb("#F2F6F3"),
  above: 4.2mm, below: 4.5mm, breakable: false, sticky: true)[
  #tag[첫 단서]
  #v(1mm)
  #body]
#let solution-step(n, body, title: []) = block(width: 100%, above: 4mm, below: 4mm,
  breakable: false)[
  #grid(columns: (if mobile { 5.4mm } else { 8mm }, 1fr), align: top,
    [#tag[#n.]], [
      #if title != [] {
        text(font: sans, size: if mobile { 9.5pt } else { 10.4pt }, weight: "bold", fill: accent-color, title)
        parbreak()
      }
      #body
    ])
]
#let alt-title(body) = block(above: 5mm, below: 2.4mm, sticky: true)[
  #text(font: sans, size: if mobile { 10pt } else { 11pt }, weight: "bold", fill: warm)[다른 풀이 · #body]]
#let teaching-note(body) = block(width: 100%, inset: (x: 2.7mm, y: 2mm), fill: rgb("#F7F3EC"),
  above: 3mm, below: 2mm, breakable: false)[
  #text(font: sans, size: if mobile { 8pt } else { 8.5pt }, weight: "bold", fill: warm)[지도 메모]
  #v(0.8mm)
  #text(size: if mobile { 9.5pt } else { 10pt }, body)]
#let comparison(dir, body, analog: none, detail: none) = block(width: 100%, breakable: false, inset: (left: 2.6mm, top: 0.8mm, bottom: 0.8mm),
  stroke: (left: 1.25pt + rgb("#A2B7AA")), above: 2.7mm, below: 1mm)[
  #text(font: sans, fill: quiet, size: if mobile { 8.5pt } else { 9pt })[
    #strong[전년 같은 번호 · #dir] #body
    #if analog != none {[#linebreak()#strong[#analog] #detail]}]]
#let diagram(file, desc, caption, width-limit: none) = block(width: 100%, above: 1.8mm, below: 2.3mm, breakable: false)[
  #align(center, layout(region => image("/" + file, alt: desc, width: if width-limit != none {
    calc.min(region.width, width-limit)
  } else if mobile { region.width } else { 121mm })))
  #align(center, text(font: sans, size: if mobile { 8pt } else { 8.5pt }, fill: quiet, caption))]
#let chapter-break() = pagebreak(weak: true)
#let unit-break() = chapter-break()
#let item-break() = if mobile { pagebreak(weak: true) } else { v(7mm, weak: true) }

#let note-link(target, body) = block(above: 3mm, below: 2mm)[
  #link(target)[#text(font: sans, size: 9pt, weight: "bold")[#body]]]
#let proof-head(area, number, title) = block(breakable: false, sticky: true, below: 4mm)[
  #line(length: 100%, stroke: 1pt + accent-color)
  #v(2mm)
  #tag[심화 증명 · #area #(number)번]
  #v(3mm)
  #heading(level: 3, bookmarked: true, outlined: true)[#text(font: sans, size: if mobile { 16pt } else { 21pt }, weight: "bold")[#title]]
]
#let proof-section(title, body) = block(above: 5.6mm, below: 4mm)[
  #block(sticky: true, below: 1.7mm)[#text(font: sans, weight: "bold", fill: accent-color, title)]
  #body]
