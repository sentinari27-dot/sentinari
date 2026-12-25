# Sentinari Manual Video Script

**Target length:** 5–7 minutes  
**Primary editor:** Video Studio at `/ui/video`  
**Optional visual inserts:** Wan 2.1 Studio at `/ui/wan21`

Use each narration block as a separate scene. The **Visual direction** column can be used as the workspace-tour context or as a Wan cinematic prompt.

| Scene | Visual direction | Narration |
|---|---|---|
| 1. Opening | Sentinari home screen; show the local health indicator and workspace navigation. | “Welcome to Sentinari, a local research and production workspace. Sentinari brings evidence retrieval, analysis, reporting, citation-aware writing, and video production into one recoverable desktop system.” |
| 2. Research principle | Show a research question entering the workspace, followed by source records. | “The operating principle is evidence first. Define the question, retrieve primary material, inspect provenance, and only then ask the model to synthesize. Generated prose is a draft until its claims and citations have been checked against the original source.” |
| 3. Workspace tour | Open `/ui/video`; show the workspace selector and the three information cards. | “The Video Studio turns a workspace into a narrated tour. Select a workspace, add custom context, and generate a short script containing the user activity, the background automation, and the concrete outcome.” |
| 4. Edit before render | Show the title, subtitle, badge, cards, and narration fields being edited. | “Every generated element remains editable. Correct the terminology, remove unsupported claims, and make the narration match what the screen actually demonstrates before rendering.” |
| 5. Narration and annotations | Show TTS controls, the canvas, a pen annotation, and the automatic pause. | “Sentinari can synthesize narration, record the workspace canvas, and pause when an annotation is drawn. This keeps callouts readable and gives the researcher control over the final explanation.” |
| 6. Export | Show the render job, MP4 output, and SRT subtitle file. | “The render pipeline combines scene frames, neural narration, optional ambient music, subtitles, and FFmpeg export into a reviewable MP4 and an accompanying SRT file.” |
| 7. Cinematic editor | Open `/ui/wan21`; show a preset, prompt, negative prompt, camera motion, and gallery. | “The second editor is the cinematic workspace. It accepts a visual prompt, negative prompt, preset, camera motion, duration, frame rate, and resolution, then produces a short local MP4 for the gallery or for use inside a larger presentation.” |
| 8. Runtime honesty | Show the status panel and a local model path or health result. | “The status panel matters. Sentinari distinguishes between a local model that is ready, a deterministic renderer, and a configured interface whose full model weights are not installed. The video must describe what the current runtime actually did.” |
| 9. Gemma local mode | Show local Gemma 4:26B path and a short model response. | “With Gemma 4:26B available, model-assisted scriptwriting and research synthesis can remain local. This protects private research from unnecessary cloud transmission, subject to the limits of the installed runtime and the quality of the indexed evidence.” |
| 10. Fallback mode | Show provider settings without revealing a key; show an unavailable-local-model message and a configured remote provider label. | “If Gemma is unavailable, the user can configure a valid OpenAI-compatible or Gemini provider. Keys belong in environment variables or an approved secret store, never in source code, the video, or the installer.” |
| 11. Citation warning | Show a source record, DOI or URL, and a citation review step. | “A remote model can help search, organize, and format citations, but it cannot make an unsupported citation true. Always open the original source and verify the author, date, title, identifier, and claim.” |
| 12. Word APA 7 workflow | Show a highlighted paragraph, source candidates, one manually selected source, the citation at the paragraph end, Insert Bibliography, and Clear Results. | “The Word assistant follows a deliberate APA 7 workflow: highlight the sentence or paragraph, paraphrase and search, manually select the source, insert the APA 7 citation at the end of the selected text, select Insert Bibliography to update Word’s reference manager, clear the results, and repeat.” |
| 13. MSIX distribution | Show the MSIX build folder, version number, and Microsoft Store submission flow. | “The release workflow targets Microsoft Store distribution. Submit the MSIX through Partner Center for certification and Store signing. Manual sideloading is excluded from the supported distribution path.” |
| 14. Disclaimer and license | Show the APA 7-only notice, disclaimer, and license screen. | “This add-in supports APA 7th Edition only. Other formats require a separately developed module. Generated paraphrases and source metadata require human verification, and private keys or API credentials must never be embedded in the package.” |
| 15. Recovery | Show the source folder, manifest, package, certificate notes, and release checklist. | “The release record is part of the product. Keep the source revision, manifest, package, signing details, model configuration, and verification notes together so a future platform update cannot erase the application’s recovery path.” |
| 16. Closing | Return to Sentinari home and show the two video editor links. | “Sentinari is most reliable when it remains inspectable: evidence is visible, model status is explicit, generated claims are reviewed, and every release can be rebuilt. That is the path from a useful research tool to a durable personal platform.” |

## Suggested Wan insert prompts

These are visual-only prompts and should not be used as factual claims:

1. `Cinematic slow dolly through a quiet local research workstation, blue monitor light, orderly folders, subtle data visualization reflections, realistic documentary lighting, no readable text.`
2. `Smooth crane movement across a dark scientific knowledge graph made of luminous nodes and thin connecting filaments, restrained cyan and amber palette, cinematic depth of field, no logos, no readable text.`
3. `Slow orbit around a secure desktop archive containing a manuscript, source cards, an MP4 timeline, and a signed package envelope, realistic studio lighting, no readable text.`

## Production notes

- Keep each narration block intact when using Video Studio's TTS.
- Replace any sentence whose wording exceeds the verified behavior of the current build.
- Do not show API keys, certificate private keys, passwords, or private source content in the recording.
- Add the version number and build date as a final title card.
- Show the APA 7 workflow explicitly: highlight, paraphrase and search, manually select the source, insert citation at the selection end, insert bibliography, clear results, and repeat.
- Show the APA 7-only notice and the disclaimer/license screen before the closing title card.
