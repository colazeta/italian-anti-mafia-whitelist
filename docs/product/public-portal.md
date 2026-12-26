# Public portal

The public site runs on [GitHub Pages](https://colazeta.github.io/italian-anti-mafia-whitelist/). The Italian interface uses a single set of routes and controls for desktop and mobile.

## Consult the archive

- **Registro** opens the current national view. Search by company name or code, or narrow the results by Prefettura and state. Press Enter in the search field to move to the results. Open a row to read its source and dates.
- **Altri filtri** selects the presentation of individual, grouped or corporate positions, the legal form and the section. Only applicable controls appear for documentary coverage. **Fonti e file** identifies the selected editions. On phones **Ordina e CSV** opens sorting, page size and export controls.
- **Prefetture** shows source availability, including partial coverage. A documentary count cannot supply individual names. An application does not establish enrolment.
- **Statistiche** and **Storico** use the historical register. Opening either section or the historical archive can load the large historical file. The national search does not request that file.
- **Robot**, **Tempi elettorali** and **Metodo e fonti** are under **Altro** on narrow screens. Escape, a selection or a click outside closes that menu. The privacy notice remains in the title bar.

On a screen up to 760 CSS pixels wide, four destinations and **Altro** share a fixed bottom bar. Long tables reuse the source headers as field labels. The historical register shows its first five columns and opens the complete record on tap, Enter or Space. Escape closes the record and restores focus. Returning to the national register from another section retains its current search in page memory. Reselecting the current tab returns to the top.

## Home screen and freshness

The web app manifest uses relative URLs under the project's own Pages path. A home screen launch on a compatible browser opens the national register in a standalone window. The two PNG icons are rendered from the filing drawer in the title bar. The site requires a connection. There is no service worker, offline copy of the register, persistent search history or new external asset host. The existing public data selection, verification and export rules still apply.

## Verification

Run the public portal tests with the reviewed Pages build. The browser suite covers 320, 390, 768 and 1440 CSS pixels, keyboard navigation, the menu, filtered search, grouped records, download controls, source dates and the historical detail dialog. The publication validator permits the manifest and the two named icons alongside the existing files.
