STEP: Make the file that we must hand in. Without it the entry can be refused, however good the product is.

1. Read what the rules say about it, below and in .allnighter/sources: its parts, its order, the number of pages, the form. If the organisers give a template, use it: ask the user to download it, and fill it in without changing its parts. Then skip point 2.
2. Write .allnighter/hand-in/source.html. For slides, each slide is a <section> of exactly one page:
   <style>@page { size: 1280px 720px; margin: 0 } body { margin: 0 } section { width: 1280px; height: 720px; box-sizing: border-box; padding: 64px; overflow: hidden; break-after: page }</style>
   For a document, use @page { size: A4; margin: 20mm } and no sections. Pictures are files beside it, and nothing is loaded from the internet.
3. What belongs into slides, if the rules name nothing else: the user and their moment, the product as a big picture, how it works, the proof with its numbers, what is new against the closest rival, what comes next. One thought on each slide, as a sentence that says the result, at most 25 words beside it, and text that can be read from the last row. Use the look of the product.
   If the product doesn't exist yet, because this round asks only for an idea, show the plan honestly: a sketch, what was tried already, and what comes in which week. Never call something finished that isn't.
4. Every number needs its recorded proof. Use the criteria's own words where they fit.
5. Run: allnighter paper "<what the rules want, word for word as below>" .allnighter/hand-in/source.html   A finished file works too: allnighter paper "..." deck.pptx
   It prints the PDF, counts the pages and finds what is cut off. Look at the result yourself, page by page, and repair what looks bad.
6. Never upload it. Tell the user where it is and until when they must hand it in.
