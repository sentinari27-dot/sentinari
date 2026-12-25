# Sentinari Operational Manual

**Edition:** 1.0 draft  
**Purpose:** Operating reference for the Sentinari research platform, its two video editors, local Gemma inference, citation workflows, and MSIX distribution.

## 1. What Sentinari is

Sentinari is a local research and production workspace. Its core functions are:

- research chat and indexed knowledge retrieval;
- source discovery and citation-aware writing;
- pattern discovery, assessment, engineering, and review workspaces;
- document and report generation;
- a Video Studio for narrated workspace tours;
- a Wan 2.1 cinematic workspace for short visual clips;
- local model execution through the configured Gemma/LLM gateway.

The safest operating rule is simple: treat generated text as a draft until the underlying evidence, citations, and output have been checked by the researcher.

## 2. Launch and health checks

1. Start the Sentinari server using the project launcher appropriate to the installation.
2. Open the local health endpoint, normally `http://127.0.0.1:8099/health`.
3. Confirm that the model runtime is available before starting a long generation job.
4. Open the application home page and use the Help or workspace navigation links.

The application is designed to remain usable when the model is offline, but model-assisted operations will either use a deterministic fallback or report that a provider is unavailable.

## 3. Research workflow

### 3.1 Recommended sequence

1. Define the research question and the intended output.
2. Search or ingest primary material.
3. Inspect the returned source records and provenance.
4. Ask Sentinari to synthesize only after the evidence set is adequate.
5. Review every citation, claim, number, and quotation against the original source.
6. Export the report, manuscript, or video assets.

### 3.2 Citation discipline

Sentinari can format and attach citations, but no model should be treated as the source of truth. A citation is acceptable only when the researcher can identify the original publication, record, DOI, URL, or other stable source reference.

Search providers such as Crossref, OpenAlex, PubMed, and other configured data services are separate from the language model. If the local Gemma model is unavailable, the search services may still work, while AI-assisted synthesis may require a configured remote provider.

## 4. Video Editor A — Video Studio

**Route:** `/ui/video`  
**Primary purpose:** narrated workspace tours and broadcast-style presentation videos.

### 4.1 What it does

Video Studio combines:

- workspace selection;
- Gemma-generated narration and scene cards;
- editable title, subtitle, badge, and card descriptions;
- neural text-to-speech;
- a browser canvas for live tour recording and annotations;
- ambient music selection or upload;
- FFmpeg-based MP4 rendering;
- SRT subtitle output.

### 4.2 Standard operating procedure

1. Open `/ui/video`.
2. Choose the workspace to explain.
3. Add optional custom context, such as the target audience or the research problem.
4. Select **Generate Gemma Script**.
5. Review and edit the generated title, subtitle, three information cards, and narration.
6. Generate narration audio with the selected voice.
7. Start the workspace tour or use the prepared cards as a slide presentation.
8. Use the pen or box annotation tool when a visual callout is needed. Drawing pauses the tour so the annotation remains readable.
9. Select or upload background music and adjust the mix.
10. Render the MP4.
11. Save the MP4 and SRT files, then review the complete video before distribution.

### 4.3 Script-generation behavior

The script endpoint is `/api/playground/video/gemma-script`. It asks the configured gateway for a concise documentary narration and JSON scene structure. If the gateway is unavailable, Sentinari returns a deterministic workspace script based on the registered workspace metadata.

The render endpoint is `/api/playground/video/render-job`. Rendering runs as a background job and produces an MP4 plus an SRT subtitle file.

### 4.4 Good narration format

Use one idea per sentence:

1. What the researcher sees.
2. What the researcher does.
3. What the background system does.
4. What evidence or output is produced.
5. What the researcher should verify next.

Avoid claiming that a model performed an action unless the application telemetry or output confirms it.

## 5. Video Editor B — Wan 2.1 Studio

**Route:** `/ui/wan21`  
**Alternate route:** `/ui/t2v`  
**Primary purpose:** short cinematic visual clips.

### 5.1 Controls

- **Cinematic Vision Prompt:** describes the scene, subject, lighting, composition, and camera motion.
- **Negative Prompt:** describes artifacts or visual properties to avoid.
- **Preset:** loads a prepared visual style.
- **Resolution:** selects the output dimensions.
- **Duration:** currently constrained to a short clip window.
- **FPS:** controls motion smoothness and render cost.
- **Camera Motion:** describes the intended movement, such as a dolly, orbit, or crane.

### 5.2 Standard operating procedure

1. Open `/ui/wan21`.
2. Check the model/runtime status panel.
3. Select a preset or write a prompt.
4. Add a negative prompt for common failure modes.
5. Choose resolution, duration, FPS, and camera motion.
6. Generate the clip.
7. Review the result in the gallery.
8. Download the MP4 or dispatch it into the wider Video Studio workflow.

### 5.3 Current implementation status

The interface and API are prepared for Wan 2.1 T2V-14B. In the current checkout, the `wan21_lab.py` generation function creates a deterministic cinematic local MP4 using image frames and FFmpeg; it detects the expected Wan model directory but does not yet invoke a full Wan diffusion pipeline. The manual therefore treats this editor as a cinematic local renderer unless the actual Wan weights/runtime are installed and wired into `generate_wan21_video_clip`.

This distinction prevents the manual or a promotional video from claiming that a diffusion model generated a clip when the current backend produced a procedural render.

## 6. Local Gemma operation

The preferred local path is the Gemma 4:26B GGUF installation:

`E:\sentinari\Gemma\gemma-4-26B-A4B-it-qat-q4_0-gguf`

The Word APA add-in now starts its own local Gemma bridge on demand. Sentinari's main application uses its configured LLM gateway and local runtime settings. These are separate launch paths and should not be assumed to share the same process or port.

### 6.1 If Gemma is unavailable

Sentinari should report the local model as unavailable rather than silently inventing evidence. The user can then configure a valid remote provider for model-assisted work.

The practical fallback options are:

- an OpenAI API key with the configured OpenAI-compatible provider;
- a Gemini API key with the configured Gemini provider;
- another explicitly configured OpenAI-compatible endpoint.

API keys must be stored in environment variables or the application's approved secret mechanism, never in source code, a Word document, a video script, or an MSIX package.

Remote fallback can provide language-model synthesis, search planning, and citation formatting. It does not make a citation true by itself: the original source still has to be retrieved and checked.

## 7. Word APA 7 workflow

The Word add-in supports APA 7th Edition only. It is not a general citation-style converter.

Use this exact repeatable workflow for each sentence or paragraph:

1. Highlight the sentence or paragraph in Word.
2. Select **Paraphrase Selection** if you want a paraphrase. This action is independent from source search.
3. Select **Search Sources** to search online source metadata for relevant candidates. If no records are found, try a shorter, more specific highlighted passage.
4. Review the returned candidates and manually select the source that genuinely supports the claim.
5. Select **Insert APA 7 Citation at Selection End**. The citation is inserted at the end of the selected text and the source is added to Word's reference manager when the Word API supports it.
6. Select **Insert Bibliography** immediately after inserting the citation. This updates the Word citation reference data and adds or refreshes the APA 7 References section.
7. Select **Clear Results** before processing the next sentence or paragraph. This clears only the visible candidates; saved document sources and citations remain.
8. Repeat the sequence for the next highlighted passage.

The user must choose the source. The add-in does not silently decide which search result supports the claim. Search metadata is not proof; inspect the original source before submission.

MLA, Chicago, Harvard, Vancouver, IEEE, OSCOLA, and other formats require a separately developed format module. Contact the developer if another format is required.

## 8. MSIX distribution

The intended distribution route for the Word add-in package is the Microsoft Store. Manual sideloading is excluded from the supported release workflow.

### 8.1 Microsoft Store

For Microsoft Store distribution, submit the MSIX through Partner Center. Microsoft signs the package during the Store publishing process; you do not need to purchase a CA-trusted certificate merely to submit an MSIX package to the Store.

### 8.2 Public direct distribution

For distribution outside the Store, use Azure Artifact Signing or a publicly trusted code-signing certificate. A self-signed certificate will require a separate trust-installation step on every user's machine and is not a suitable public release certificate.

### 8.3 Release checklist

- increment the package version;
- make the publisher identity in the manifest match the signing identity;
- build the MSIX with `makeappx.exe`;
- sign it with `signtool.exe` or an approved signing service;
- verify the signature on a clean Windows profile;
- submit the MSIX package to Partner Center for Store certification and signing;
- install the Store-distributed package;
- verify local HTTPS, model status, paraphrasing, source search, citation insertion, and video export;
- archive the exact source, manifest, package, signature metadata, and release notes.

## 9. Disclaimer and license

The package must ship with the project disclaimer and license terms. See `DISCLAIMER.md` and `LICENSE.md` in the add-in project. The disclaimer states that the software is a research aid, source metadata and generated paraphrases require human verification, the add-in supports APA 7th Edition only, and API keys and private signing keys must never be embedded in the package.

## 10. Troubleshooting

### Store-installed Word add-in does not load

- Confirm the HTTPS server is running.
- Open `https://localhost:3000/taskpane.html` and resolve any certificate warning.
- Close Word and restart the Store-installed application.
- Confirm that the add-in's service endpoint and manifest still point to the packaged HTTPS origin.

### Local Gemma does not respond

- Confirm the 26B GGUF and projector files exist.
- Confirm `llama-server.exe` exists.
- Check the model server log.
- Check that the configured port is not already occupied.
- Try a short prompt before a long research request.

### Search works but synthesis fails

This usually means that the search provider is available but the configured language-model provider is not. Select or configure Gemma, OpenAI-compatible, or Gemini according to the deployment policy.

### Video renders but the narration is wrong

Edit the narration before rendering. The generated script is a production draft, not an evidence approval. Re-run the script with narrower custom context and explicit claims that must be included or excluded.

## 9. Release principle

Every distributed artifact should include the application version, model/provider status, build date, source revision, known limitations, and a short verification record. This is the best protection against future platform updates making the app disappear without a recoverable installation path.
