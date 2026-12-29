# Public portal

The public site runs on [GitHub Pages](https://colazeta.github.io/italian-anti-mafia-whitelist/). The Italian interface uses a single set of routes and controls for desktop and mobile.

See the [page inventory and review rubric](frontend-review.md).

## Consult the archive

- **Panoramica** opens at the site root. Its four aggregate files are independent of both nominal downloads. The access balance checks every date, count and the selected register’s integral/partial authority partition before rendering. This partition does not certify complete or current official coverage. The historical comparison asks for confirmation before requesting the 113 MB nominal archive; cancellation leaves the overview intact. Equal cells represent regions schematically. Percentages use individually accessible presences divided by published presences, rounded down, alongside a table with exact counts. Authority regions do not identify company locations. Follow a region to its directory, e.g. `#prefectures/cal`. Official edition dates and consultation dates are kept separate. The national search opens the register with a fresh query held in memory. The installed shortcut still opens `#registry`.
- **Verification**. Run `node tests/public_overview.cjs` with the reviewed Pages build on localhost port 8765. The test covers a mismatched aggregate, retry, keyboard and button cancellation, explicit historical confirmation, Back, seven widths and no download of row files before search or confirmation.

- **Registro** opens the current national view. Combine company names, codes and Prefettura names with a reported section (e.g. “sezione V”). Section numbers refer to the source, including activities merely requested. Highlighting covers matches in the visible name or authority, including punctuation-free name searches. Other matches can come from alternate names and source codes. The magnifier beside the authority list opens a searchable picker. Use arrows and Enter to select or Escape to cancel. Press Enter in the search field to move to the results. Open a row to read its source and dates.
- **Filtri** selects the presentation of individual, grouped or corporate positions, the legal form and the section. Check multiple states to accept any of them. Source date bounds are inclusive and also apply to observation dates. The live total reflects the current grouping. Remove individual criteria above the results. Only applicable controls appear for documentary coverage. **Fonti** identifies the editions. The sort icon opens sorting and page size. The download icon exports the filtered corporate rows across pages.
- **Dates and scope**. Select anywhere on a row, including its date. The Date tab or expanded minimal record identifies consultation dates, which can differ from publication dates. On phones, **Fonti** contains national coverage and archive controls. Rows use abbreviated labels, while the file retains the source status and separates applications from enrolments. The Prefettura count opens national totals. Partial coverage warnings stay with the selection. **Archivio** asks before opening the 113 MB historical register.
- **Prefetture** opens row details with one tap on the name, count or arrow. Use **Apri registro** inside the details to open the corresponding results. The screen shows source availability, including partial coverage. A documentary count cannot supply individual names. An application does not establish enrolment.
- **Statistiche** opens a [verified aggregate of the historical register](public-statistics.md). Changing the Prefettura or the period uses that same file. Selecting a bar asks before fetching the historical rows. If the aggregate cannot be verified, the page offers to compute the charts from the 113 MB historical register with the same explicit confirmation. **Storico** and **Archivio** still ask before downloading that register. National search remains independent.
- **Storico per Prefettura** keeps keyboard focus on the Prefettura selector after a change. Each **Apri** button names its register and population for screen readers. Opening a series moves focus to the **Variazioni** heading even when only one edition exists or the dates cannot be ordered. The current series stays marked in the list. The offline Chromium test in `tests/test_public_history_browser.py` checks this at 320, 390 and 1440 CSS pixels.
- **Robot**, **Tempi elettorali** and **Metodo e fonti** are under **Altro** on narrow screens. Escape, a selection or a click outside closes that menu. The privacy notice remains in the title bar.

On a screen up to 760 CSS pixels wide, four destinations and **Altro** share a fixed bottom bar. Long tables reuse the source headers as field labels. The historical register shows its first five columns and opens the complete record on tap, Enter or Space. Escape closes the record and restores focus. Returning to the national register from another section retains its current search in page memory. Reselecting the current tab returns to the top.

## Visual language

The portal uses navy navigation, a yellow section marker, white data surfaces, tabular figures and the archive drawer symbol. Light and dark themes share semantic colours, type, spacing and focus rules in styles.css. Above 1279 px, title and navigation share a bar. Below 761 px, navigation moves to the bottom and compact lists show their title in the top bar. The moon button chooses the light or dark palette. **Compatta / Comoda** changes row spacing independently of how minimised positions are grouped. Only explicit theme and spacing choices are saved in local storage. If unavailable, both controls still work in memory. Queries and position IDs are never saved. The selected authority continues to be part of the public URL.

At 1100 CSS pixels and above, **Cartelle** toggles the optional directory. It drives the same authority, status, section and year controls as the register. A delayed or unavailable region directory does not block the search. Source year refers to the displayed date, which can be an observation date.

**Fascicolo impresa** opens one published row at a time. The arrows move among named positions across all filtered pages, skipping minimised rows and retaining the open tab. Swipe horizontally in the phone detail area or use the keyboard arrows. At 1024 px and above the list stays interactive beside the selected record. Escape returns focus to the selection. **Date** orders application, listing and expiry dates from this row only. A source reference or observation date is labelled separately, even if it is the only date available. It does not infer a cancellation from expiry or attribute other editions to the same company. **Fonti** distinguishes direct files from authority pages. The same source link remains in the footer on all three tabs. Expand **Riferimenti tecnici** to copy the authority, list, date basis, series, published position ID when available and URL. If clipboard access fails, the references can be selected manually. **Dati pubblicati** exposes the existing approved fields. A position ID does not imply a page or row coordinate. Minimised groups still expand inline. The compact name key ignores punctuation for discovery only and cannot join records or change exports.

On phones wide tables become lists. Rows with the `fold` class show the essential fields and open the others on tap; exceptions, such as a source to be verified, stay visible in the closed row. Filter panels keep native controls, so the phone shows its own pickers.

Text on screen names things and prevents misreadings. Limits that change the meaning of a figure stay next to it, such as an application not being an enrolment. Method notes sit in panels that open on request. Loading states are announced to screen readers without being shown.

## Movement between sections

- Each section keeps its scroll position. The national register also keeps its page, filters and open rows.
- Filters update the results through `patch()` in `app.js`. It changes only the nodes that differ, so the search field, its caret and the phone keyboard are not interrupted. Handlers in redrawn sections use `on…` properties, because a second listener on a kept node would run twice.
- The company index is checked and sorted in batches, with a pause between them. The order is the same as a single sort.
- The national dossier occupies the phone screen and returns focus to the selected row on close. In the historical archive a record opens in a panel from the bottom. The close button, Escape, a tap outside, a downward drag or the Android back gesture closes it.
- Loading states use one skeleton, and data arriving later must not move what is already on screen. The browser suite checks this.

## Home screen and freshness

The web app manifest uses relative URLs under the project's own Pages path. A home screen launch on a compatible browser opens the national register in a standalone window. The two PNG icons are rendered from the filing drawer in the title bar. **Altro** offers the installation where the browser supports it, and names the two steps on Safari. The site requires a connection. There is no service worker, offline copy of the register, persistent search history or new external asset host.

The browser asks the server for every data file on each visit and reuses its cached copy only when the server confirms that nothing changed. The historical archive is excluded: it names individuals and is never stored by the browser (`no-store`). The existing public data selection, verification and export rules still apply.

## Verification

Run the public portal tests with the reviewed Pages build. The browser suite covers 320, 390, 768 and 1440 CSS pixels, keyboard navigation, the menu, filtered search, grouped records, download controls, source dates and the historical detail dialog. A phone pass in light and dark checks kept scroll positions, uninterrupted typing, folded rows and layout stability. The publication validator permits the manifest and the two named icons alongside the existing files.

## Release screenshots

The Public retro portal workflow runs `node tests/live_screenshots.cjs` against the local build and then in a read-only job after the Pages deployment and its verification succeed. The latter uses the deployment URL and checks the loaded interface bytes against the checkout. The job saves the first registry screen, the directory and an expanded authority at 320×640, 360×800, 390×844 and 1440×900. It checks horizontal overflow, row visibility and opening behaviour in Chromium. It does not open individual company files or query private data. No additional scheduler or write permissions are needed.

Download `live-screenshots-<sha>-<attempt>` under the run's Artifacts. Each run has its own scope and the attempt suffix separates retries. PNGs and a timestamped UTC manifest with geometry and revision expire after 30 days or earlier under repository retention settings. Compare identically named frames between runs. A post-release failure flags the deployed version for review and does not undo a deployment.

## Quality of the national register

Open `#quality` from the monitor or the source directory. The page checks the access balance for each series, including its date, before displaying searchable authority totals. The smallest remaining counts appear first. No additional nominal index is requested. Opening a row shows the role of each series and distinguishes the observation date from the source reference.

The optional evidence button uses the existing public robot branch. It requires a successful stamp for the same attempt and matches every authority, series, digest, role, date and access count. Failure leaves the register usable and labels the comparison unavailable. The comparison is dated. A matching archived digest alone cannot establish that an edition is the latest or all physical rows are accounted for. The time from discovering a link to the first matched capture is measurable for a subset only.
