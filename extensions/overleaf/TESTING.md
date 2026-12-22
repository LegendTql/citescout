# Manual smoke checklist (Overleaf)

No automated browser tests exist (real Overleaf needs a login); run this before a release.

1. Build: `cd extensions && npm install && cd overleaf && node build.mjs`. In Chrome/Chromium open
   `chrome://extensions`, enable Developer mode, "Load unpacked", pick `extensions/overleaf/dist`.
2. Start the server (`citescout serve`), run `citescout serve --show-token`. Open the extension's
   Options page, keep `http://127.0.0.1:47321`, paste the token, Save. The Mode select must show `auto`
   (default: the server chooses, slots when it has an index); `slots`, `pipeline` and `agent` stay
   selectable, and a stored invalid mode falls back to `auto`.
3. Open a LaTeX project at `https://www.overleaf.com/project/...`. Select a sentence in the editor.
   **[GUESSED from Overleaf's source: the menu class names]** Expect a CiteScout button (open-book icon) in Overleaf's own selection menu, after a divider, same size/colour as "Add comment" and the
   writing-tools button and lined up with them. It must survive re-selecting and a window resize, and
   pressing it must not close the menu before the panel opens. Hover (and Tab to) the button: a dark label
   "Find citations" appears to its right, same look as Overleaf's "Add comment" tooltip (no browser
   `title` tooltip); it disappears on mouse leave, click, scroll. If it is missing, report the HTML of the
   menu (DevTools, Elements, `.editor-floating-menu`, Copy outerHTML); the selectors are the constants
   at the top of `src/core/menu.ts`. The old "CiteScout" pill must appear (under the selection, after
   about 0.4 s) only when no Overleaf menu is shown. Right-click the selection: "CiteScout: find
   citations" does the same.
4. **Find**: click it. Expect a panel with the sentence highlighted and candidates (title, venue,
   badges, evidence quote). A triple-click selection works the same as a drag selection.
5. **Insert**: click Insert. Expect `~\cite{key}` inside the sentence: at the end of the highlighted
   anchor words, or before the final period when the whole sentence is the anchor; with an existing
   `\cite{a}` right there, `\cite{a,key}`. One Ctrl+Z undoes it. Then the panel shows "Adding to
   refs.bib…", the editor switches to the `.bib` file and back to your `.tex`, and the entry is at
   the end of the `.bib` (blank line before it); a toast says "BibTeX added to refs.bib." and the
   no "Could not switch back" message appears when the editor is back on your .tex (it may be scrolled elsewhere);
   repeated identical toasts do not stack (at most 3 shown). **[GUESSED: opening a file by clicking its file-tree row]** if the file does not
   open, the BibTeX must be in the clipboard and the toast must name the file; row selectors are in
   `src/core/bibfile.ts`. **[GUESSED: Ctrl+End reaching the end of a long .bib]** test with a `.bib` of
   several hundred entries: the new entry must be the last one, not in the middle. Insert the same
   candidate again: no second copy (`already in`). **Insert a second, different candidate on the same
   sentence (after the first Insert switched to the .bib and back): its key must join the first cite,
   `\cite{a,b}`, at the same spot, and nothing may ever land in `\end{document}`.** A candidate that is already in your bibliography
   (`existing_bib_key`) only inserts the cite. Project with several `.bib` files and no default name:
   the panel shows, as soon as the results appear and above the sentence, "Add BibTeX entries to:" with
   one pill per .bib file, nothing selected, accent-coloured; every Insert is disabled (tooltip "Choose a
   .bib file first") until you click a pill; the picked pill turns blue and stays; you can pick another at any time;
   a project with one .bib shows no selector. With no `.bib` in the file tree: the cite is inserted, the BibTeX is copied and the toast says
   no .bib file was found. Edit the sentence after Find and press Insert (scrolling away no longer matters, see 9e): nothing is
   inserted in the editor, the cite is in the clipboard and the toast says "Could not find the sentence in
   the editor (scrolled away or edited). ~\cite{key} copied." The BibTeX is still added to the .bib. Check `~/.local/share/citescout/feedback.jsonl` has a
   `"client":"overleaf"` record. Reject removes the candidate and records `reject`.
6. **BibTeX**: click BibTeX, paste anywhere: the entry is in the clipboard.
7. **No "Insert at end of this .bib" button** (removed in round 8): with a `.bib` open or not, candidates show
   Insert, BibTeX and Reject only. The empty panel shows the hint line and no scan button (the header one stays).
   If the open-file selector is wrong (the header scan button names the wrong file), the file-tree selector in
   `src/core/editor.ts` (`activeFileName`) is wrong for the current Overleaf: report the HTML of the
   selected file-tree row (DevTools, Elements, right-click the highlighted file, Copy outerHTML) and the
   file name.
8. **No caret fallback**: put the caret at the very end of the file (inside `\end{document}`) or click
   into the file tree, then press Insert: the cite goes to the sentence anyway (found by its text), never
   to the caret. If the same sentence text occurs twice in the visible lines, nothing is inserted (clipboard).
9. **Scan**: with a `.tex` file open click "Scan <file>.tex". Expect the confirm "Scan up to 20 claims
   and 50 citation checks in intro.tex (about $X)?"; after OK the panel shows "Scanning intro.tex ..."
   with the stage and count and a Cancel button, then shows only issues of `intro.tex` (see 9a). Cancel in
   the confirm dialog does nothing. With a `.bib` open (or nothing open) it says "Open a .tex file to
   scan it." A same-named file in two folders: the server's error listing the project's .tex files is shown.
   Options page: card layout, "Show"/"Hide" on the token, "Test connection" shows a green "Connected: CiteScout <version>, ..." box or a red error box; Save runs the same check. The toolbar icon is the open-book glyph and clicking it opens the options page.
9b. **Round 5 (folders, confirmation, long selection)**: **[GUESSED: folder layout of the file tree, the
   folder's children in a `ul` that is the folder row's next sibling, or inside the row]** open a project with
   several folders that each hold `main.tex`, `sections/01_introduction.tex` and a `.bib` (e.g. ATC26/, HPCA26/,
   Ppopp26/). Open `HPCA26/sections/01_introduction.tex`: the button says "Scan 01_introduction.tex", its
   tooltip shows the full path; click it: a card in the panel (not a browser dialog) says "Scan
   01_introduction.tex?", the sentence/citation limits and "Estimated cost: about $... This is an estimate,
   not a limit."; Cancel brings back what the panel showed; Scan runs and the heading reads "Scan of
   HPCA26/sections/01_introduction.tex" with only that file's issues. If the path cannot be read from the tree,
   the server answers "matches several .tex files" and the panel asks "Several files are named ...
   Which one is open?"; pick one, the scan runs again without a second cost card. If this chooser ever
   appears, report the HTML of the selected file-tree row and its ancestors (the path rule is `parentFolderRow`
   in `src/core/editor.ts`). `.bib`: with the HPCA26 file open and one `.bib` under HPCA26/, Insert needs no
   selector and edits HPCA26's `.bib`, never another folder's `references.bib` of the same name; with several
   `.bib` files in the folder, the selector shows paths and lists that folder first. A `.bib` inside a
   collapsed folder is not found: the toast says to expand the folder. Find on a very long selection shows
   "That selection has about N sentences. Find handles up to M at a time: select a shorter passage, or use
   Scan for the whole file."
9a. **Scan result and Show more**: the heading is "Scan of <file>", then a summary ("3 sentences may need a
   citation · 1 problem with an existing citation", or "No problems found in <file>."), then one card per
   issue: a chip ("Needs a citation", "Key not in your .bib", ...), "Line 22", the sentence (3 lines, full text
   on hover), for citation problems the key in monospace and the details. A "Needs a citation" card with
   suggestions has "Show suggestions (N)" (closed); opening it shows the same candidates as a Find, with
   Insert / BibTeX / Reject, and the .bib selector rule. Insert puts the cite at the END of the sentence (before its final punctuation, merged into an existing
   `\cite{..}`; a second Insert gives `\cite{a,b}`) if the sentence is
   visible in the editor; if not (scrolled away, or the sentence in the file has LaTeX the server stripped,
   e.g. `\emph`, `$..$`, `~`) the cite is copied and the toast ends "Scroll to line 22 and try again." A card
   without suggestions has "Find citations": progress line + Cancel, then the result opens inside the card.
   A slot with more than 5 candidates shows 5 and "Show N more"; inserting or rejecting one of the five does
   not reveal another; "Show N more" reveals all and disappears.
9c. **Launcher and minimise (round 6)**: on a fresh project page (nothing selected) a round blue book button
   sits at the bottom-right, tooltip "CiteScout" to its left. Click: the panel opens with "Select text in the
   editor and click the book icon to find citations." and "Scan <open file>" (disabled with a reason on a
   .bib / no file; the label follows the file you switch to). The launcher is hidden while the panel is open.
   Drag the launcher up and down along the edge (stays inside the window; a plain click opens, a drag does not).
   Run a Find, insert one cite, choose a .bib, scroll; press the dash: the panel hides, the launcher returns.
   Click it: everything as it was (markers, scroll, .bib choice; Insert and the scan button still follow the
   open file). Start a scan, minimise before it ends: a green dot appears on the launcher when it finishes, and
   disappears when you open the panel. x closes: opening again shows the empty state; closing during a scan
   cancels it. Escape inside the panel minimises. A Find from the selection menu while minimised opens the
   panel. Toolbar icon on a project tab toggles the panel; on another tab (e.g. the Overleaf dashboard) it opens
   the options page; the gear in the header opens the options page. Check the launcher does not cover
   Overleaf's own buttons at the bottom right (drag it away).
9d. **Slot cards (round 7)**: a Find on a paragraph with 7-8 slots: above the cards one line "Selected text (N
   sentences)" that opens the passage (scrolls after 160 px). One card per slot: number, the slot's own text
   (2 lines, full text on hover), status chip, "5 papers" / "1 page", chevron. Only the first card with
   candidates is open; opening another keeps the rest; header click never inserts. Inside: only that slot's
   sentence with the anchor highlighted, notes, candidates, Show more, pages. Insert: the header gets a green
   "✓ 1 cited". "none needed" slots are not cards: one muted line "N sentences need no citation" opens a list.
   Minimise and restore keeps which cards are open. Scan cards: "Show suggestions" shows the same cards.
10. **Server restart**: run Find, restart `citescout serve`, run Find again: it works (the project is
    uploaded again automatically).
11. **Server stopped**: Find shows "CiteScout server not reachable at ... run `citescout serve`".
12. **Wrong token**: Find shows the token message pointing to the options page.
13. **Not logged in / zip download fails**: log out of Overleaf, Find: a message says the project could
    not be downloaded.
14. **Long scan (service worker lifetime)**: scan a large project (or set a high cap) so the scan runs
    longer than 5 minutes. Expect the progress line to keep updating and the issues to appear at the
    end (no "extension was reloaded" message). In `chrome://extensions`, "Inspect views: service worker"
    shows one short message per second, not one long request.
15. **Cancel**: start a scan, press Cancel: the panel says "Cancelled.". Start a scan again at once: it
    shows progress right away instead of waiting behind the first one (only one scan runs at a time),
    so the first job was cancelled on the server. Closing the panel or reloading the page during a
    scan also cancels it.
16. **Not your server**: stop your server and run `python3 -m http.server 47321 --bind 127.0.0.1`.
    Find shows "the process on http://127.0.0.1:47321 is not your CiteScout server ..." and the
    `http.server` log shows only `GET /v1/health?nonce=...` (no upload, no token).
17. **Insert after a triple-click or a selection ending in a space**: the cite goes before the period
    (`well~\cite{x}.`), not after it.
9e. **Insert goes to the sentence (round 8)**: Find on a sentence in `ATC26/sections/a.tex`, then (a) open another
   file (also a `.bib`), press Insert: the panel shows "Opening ATC26/sections/a.tex…", "Looking for the sentence…",
   "Adding to <bib>…"; the editor ends on a.tex looking at the new `~\cite{key}`, the BibTeX is in the right
   folder's `.bib`. (b) Stay on the file but scroll far away (several screens), Insert: the editor scrolls back and
   places the cite. (c) Scan card Insert from another file: opens the scanned file, jumps near its line. (d) Collapse
   the file's folder first: nothing is inserted, toast "Could not open <file> (expand its folder in the file tree).
   <cite> copied." (e) Edit the sentence after Find: the editor sweeps the file (a few seconds at most) and returns
   to where you were; toast "Could not find the sentence..."; if the file had to be switched, the toast says which
   file is open. **[GUESSED: the scroller is `.cm-scroller` and CodeMirror re-renders on a `scrollTop` change]** if
   the sentence is never found in a long file although it is there, report the scroller's class in DevTools.
9f. **Safe file switching (round 9)**: a project with several folders and slow-loading files. Insert from another file:
   exactly one click per file switch (watch the file tree: no double-click flicker, no second click after a slow
   load); the status line says "Opening <file>…" for as long as Overleaf needs (up to 20 s); a `.bib` entry never lands
   in a `.tex` file; if Overleaf does not finish opening a file in 20 s nothing is clicked or typed and the toast says
   "Overleaf did not finish opening <file>. ..." with the BibTeX / cite in the clipboard. **[GUESSED: how Overleaf shows
   "Loading…" in the editor pane (text or a `loading` class)]** if a file opens fine but Insert still times out,
   report the HTML around the editor while it loads (`editorLoading` in `src/core/bibfile.ts`). A `.bib` whose last
   screen has no `@type{` line (a very long abstract) is refused as "does not look like a .bib file right now".
   Scan notes read in plain words ("Scanned as part of ..., so its bibliography is used.").
9g. **Round 10 (walkthrough findings)**: (a) Find on `MapReduce~\cite{dean2004mapreduce} popularised ...` and Insert
   the same paper: the text does not change, toast "\cite{dean2004mapreduce} is already cited there.", the card reads
   "Already cited as \cite{dean2004mapreduce}"; another paper joins: `\cite{dean2004mapreduce,other}`; `\citep[see][]{a}`
   takes `b` as `\citep[see][]{a,b}`; a cite two words away is left alone (a new `~\cite{b}`). Also from a scan card.
   (b) Scan: a `cite_not_found` whose key IS in the `.bib` reads "Reference not found" with the muted line
   "Not found in DBLP, Crossref or arXiv..."; "Key not in your .bib" only when the key is missing. (c) A file in
   `Ppopp26/`: the `.bib` pills list only `Ppopp26/*.bib` (all files only when that folder has none). (d) The round
   launcher and panel do not exist on `/project` (project list), also after navigating there from an open project.
   (e) Run Find (or Scan, with an Insert and a Reject), reload the page: the panel is closed, the launcher shows its
   dot; opening it shows the result, the inserted records and no rejected candidate; Insert from it works; Close (x)
   and reload: empty. A browser restart forgets it. Session storage is read only by the service worker.
   (f) A find with more than 5 candidates shows 5; "Show N more" reveals the rest.
   Automated: `test/round10.test.ts` (it loads `src/content.ts` in jsdom with a fake `chrome`).

9h. **Round 11 (Visual find, .bib outcomes)**: (a) Visual editor on, select `The Google File System ...~\cite{old}.`,
   Find, Insert: refused with the Code-editor message and the cite in the clipboard. Switch to Code, Insert again: the
   key joins the cite at the sentence end (`~\cite{old,new}.`) and the BibTeX goes to the `.bib`; both toasts stay on
   screen (an error is never pushed out by later notes). The block remembers "Visual" and keeps it across a reload.
   (b) Find, reload, open the panel, Insert on a candidate whose key is not in the chosen `.bib`: the entry is added
   ("BibTeX added to ..."). Every Insert with a BibTeX ends with one toast: added; "... was already in <file>";
   "Choose a .bib file to add the entry; the BibTeX is in your clipboard." (the selector flashes); or a "could not"
   message. A candidate the project has under another key: "\cite{key} is already in your project's .bib files; no
   entry was added." Automated: `test/round11.test.ts`.
