# ETDP Word 365 APA 7 Add-in

This add-in provides:

- Paraphrase selected text and replace it in Word.
- Search online academic sources (Crossref).
- Insert APA 7 in-text citations.
- Insert a generated APA 7 References section from sources cited with the add-in.
- Clear the visible source-search results without deleting saved document sources.
- Register sources in the current document and (where available) the Word master reference list.

## Folder

- `D:\word-addin-apa-assistant`

## Quick Start

1. Open PowerShell in this folder.
2. Start the add-in server and trust localhost certificates:

```powershell
powershell -ExecutionPolicy Bypass -File .\start_word_apa_assistant.ps1
```

3. Validate the manifest:

```powershell
npm run validate
```

4. Sideload:

- Desktop Word:
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\start_word_apa_assistant.ps1 -SideloadDesktop
  ```
- Word on the web:
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\start_word_apa_assistant.ps1 -SideloadWeb
  ```

5. Stop local server:

```powershell
powershell -ExecutionPolicy Bypass -File .\stop_word_apa_assistant.ps1
```

## Persistent Local Install (No Admin Center)

If your tenant does not allow Integrated Apps/Admin Center deployment, use local persistent registration:

```powershell
powershell -ExecutionPolicy Bypass -File .\install_word_apa_assistant_persistent.ps1
```

What this does:

- Registers `manifest.xml` in Office development settings.
- Creates startup persistence to keep the localhost HTTPS server available
  - first choice: Windows logon task (`ETDP-Word-APA-Assistant-Server`)
  - fallback: `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`
- Starts the server immediately.

Remove the persistent setup:

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall_word_apa_assistant_persistent.ps1
```

## Taskpane Features

- `Load Selected Text`
- `Paraphrase Selection`
  - Provider options:
    - Local Gemma 4:26B bridge (`/api/LearnerGuide/paraphrase`)
    - Google Gemini API key (`gemini-2.5-flash` / `gemini-1.5-flash`)
    - No paraphrase provider (citation & reference manager only)
- `Search Sources` (Crossref API, with a shorter-query retry when the full selection returns no records)
- Select one source using the `Select for citation` radio control, open the original record to verify it, and insert its APA 7 citation at the end of the selected text.
- Citation insertion registers only the selected source with Word's built-in Reference Manager before inserting the citation field (or a plain-text fallback).
- `Insert Bibliography` should be selected immediately after citation insertion to add the APA 7 References section.
- `Clear Results` clears only the visible source lookup results so the next selected sentence or paragraph can be processed.
- `Open Windows uninstall` opens Windows Installed apps so a normal user can remove the Store/MSIX package without running PowerShell.
- This add-in supports APA 7th Edition only. Other formats require a separately developed format module.
- Process one highlighted sentence or paragraph at a time when every paragraph requires a citation. The add-in will not invent a citation when Crossref has no relevant record; use a shorter, more specific passage or verify the original research manually.

## APA and Reference Manager Behavior

- In-text citations use APA 7 author–date conventions and use native Word citation fields when the Word desktop APIs accept the source; otherwise the add-in inserts APA-formatted text.
- Journal-article references include the available author, year, article title, journal, volume, issue, page/article number, and DOI/URL metadata.
- Book, book-chapter, report, and general webpage-like records use source-type-specific reference layouts where Crossref supplies the required metadata.
- Sources are added to the current document bibliography list before a native Word citation field is attempted; the Word master list is also updated when available.
- Gemma is a local paraphrasing provider only. It does not browse, scrape, or verify internet sources. Source discovery in this build is performed by the Crossref API, which returns publication metadata rather than the full article text.
- The add-in generates a static APA 7 `References` section from sources cited through the add-in, with alphabetical ordering, double spacing, and a 0.5-inch hanging indent. This avoids depending on the APA style version bundled with a particular Word release.
- Clear Results only hides the current search results; it does not delete saved sources or the citation history in the document.

## Local Development Troubleshooting

For personal use, double-click `Launch_ETDP_APA_Gemma12B.bat`. It stops the previous local server, starts Gemma 4:12B through llama.cpp, and opens the Word desktop sideload session.

The commands below are for local development only. They are not the supported Microsoft Store distribution path for the MSIX release.

- Ensure `https://localhost:3000/taskpane.html` opens in browser without certificate warnings.
- Keep the local HTTPS server running while sideloading and while Word loads the task pane.
- The add-in server starts the local Gemma 4:26B GGUF backend on the first paraphrase request.
  It uses `E:\sentinari\Gemma\gemma-4-26B-A4B-it-qat-q4_0-gguf` and writes startup/runtime output to
  `gemma-4-26b-server.log` in this project folder. Override the paths with `ETDP_GEMMA_SERVER`,
  `ETDP_GEMMA_MODEL`, and `ETDP_GEMMA_MMPROJ` if the app is moved to another machine.
- If Word on the web blocks manual upload, use `npm run sideload:web` and check tenant add-in policy with your M365 admin.
- If manual upload in browser fails, remember this manifest uses `https://localhost:3000`; Word on the web can't reliably use your local machine unless the local server is reachable from that context.
- If desktop sideload fails, close Word, run sideload again, then reopen Word.


## Version 1.1.0 changes

- Corrected the Word bibliography XML namespace and registers sources in the current document source list before attempting citation-field insertion.
- Validates the inserted citation by checking its Word field type and instruction rather than treating an empty displayed result as proof that the field failed.
- Generates a static APA 7 References page from sources cited through the add-in, alphabetised with italics, double spacing, and hanging indents.
- Adds `Clear Results`, which clears only the visible search-results panel.
- Expands Crossref metadata retrieval to include journal volume, issue, pages/article number, editors, and publication-date details where available.
- Crossref metadata must still be checked against the original source; the add-in does not independently verify the claims in a source.
