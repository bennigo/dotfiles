// Typst header for md-typst (pandoc include-in-header). Readable tables.
//
// Pandoc wraps every pipe table in #figure(align(center)[#table(...)]).
// A figure is an unbreakable block, so a table taller than the space left on
// the page jumps to the next page and, if still too tall, runs off the bottom
// with the last rows drawn on top of each other. Letting table figures break
// fixes that; the header row repeats on each page.
#show figure.where(kind: table): set block(breakable: true)

// Cells inherit the center alignment pandoc wraps around the table, and the
// template justifies paragraphs: in narrow columns that means centred, gappy
// text. Tables read better left-aligned and ragged-right, with smaller type.
#show table: set align(left)
#show table: set par(justify: false)
#show table: set text(size: 0.9em)
#show table.cell.where(y: 0): set text(weight: "bold")
#set table(stroke: (x, y) => if y == 0 { (bottom: 0.7pt) } else { (bottom: 0.3pt + luma(200)) })
