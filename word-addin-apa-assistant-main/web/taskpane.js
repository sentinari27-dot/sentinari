"use strict";

const SETTINGS_KEY_SOURCES = "etdpApaAssistantSources";
const SETTINGS_KEY_CITED = "etdpApaAssistantCitedSources";
const STORAGE_KEY_PROVIDER = "etdpApaAssistantProvider";
const STORAGE_KEY_ETDP_URL = "etdpApaAssistantEtdpUrl";
const STORAGE_KEY_GEMINI_MODEL = "etdpApaAssistantGeminiModel";
const STORAGE_KEY_GEMINI_KEY = "etdpApaAssistantGeminiKey";
const STORAGE_KEY_OPENAI_MODEL = "etdpApaAssistantOpenAiModel";
const STORAGE_KEY_OPENAI_KEY = "etdpApaAssistantOpenAiKey";

const state = {
  sources: [],
  citedSourceIds: [],
  visibleSourceIds: [],
  selectedSourceIndex: -1
};

let ui = null;

function $(id) {
  return document.getElementById(id);
}

function logStatus(message) {
  const current = ui.status.textContent.trim();
  const line = `[${new Date().toLocaleTimeString()}] ${message}`;
  ui.status.textContent = current && current !== "Ready."
    ? `${line}\n${current}`
    : line;
}

function escapeXml(value) {
  return String(value || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

function safeText(value) {
  return String(value || "").trim();
}

function randomGuid() {
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === "x" ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

function normalizeTag(value) {
  const cleaned = String(value || "")
    .replace(/[^A-Za-z0-9]/g, "")
    .slice(0, 20);
  return cleaned || "Source";
}

function buildSourceTag(source, suffix = "") {
  const firstAuthor = source.authors?.[0];
  const authorToken = normalizeTag(firstAuthor?.last || firstAuthor?.name || "Source");
  const year = source.year ? String(source.year) : "n.d";
  return `${authorToken}${year}${suffix}`.slice(0, 40);
}

function readDateYear(item) {
  const dateParts = item?.issued?.["date-parts"] || item?.published?.["date-parts"] || item?.["published-print"]?.["date-parts"];
  if (!Array.isArray(dateParts) || !Array.isArray(dateParts[0])) {
    return "";
  }
  const year = dateParts[0][0];
  return year ? String(year) : "";
}

function parseCrossrefAuthors(item) {
  const authors = item?.author;
  if (!Array.isArray(authors)) {
    return [];
  }
  return authors
    .map((author) => ({
      given: safeText(author.given),
      family: safeText(author.family || author.name),
      first: safeText(author.given),
      last: safeText(author.family || author.name),
      name: safeText(author.name || `${author.family || ""} ${author.given || ""}`.trim())
    }))
    .filter((author) => author.name);
}

function toSourceModel(item) {
  const title = Array.isArray(item?.title) ? safeText(item.title[0]) : safeText(item?.title);
  const containerTitle = Array.isArray(item?.["container-title"])
    ? safeText(item["container-title"][0])
    : safeText(item?.["container-title"]);
  const doi = safeText(item?.DOI);
  const url = safeText(item?.URL) || (doi ? `https://doi.org/${doi}` : "");
  const source = {
    id: randomGuid(),
    title,
    year: readDateYear(item),
    authors: parseCrossrefAuthors(item),
    editors: parseCrossrefAuthors({ author: item?.editor }),
    doi,
    url,
    publisher: safeText(item?.publisher),
    containerTitle,
    type: safeText(item?.type),
    volume: safeText(item?.volume),
    issue: safeText(item?.issue),
    page: safeText(item?.page || item?.["article-number"]),
    edition: safeText(item?.edition),
    dateParts: item?.issued?.["date-parts"]?.[0] || item?.published?.["date-parts"]?.[0] || item?.["published-print"]?.["date-parts"]?.[0] || item?.["published-online"]?.["date-parts"]?.[0] || [],
    tag: ""
  };
  source.tag = buildSourceTag(source, randomGuid().slice(0, 4));
  return source;
}

function initial(name) {
  const n = safeText(name);
  if (!n) return "";
  return n
    .split(/\s+/)
    .map((part) => `${part.charAt(0).toUpperCase()}.`)
    .join(" ");
}

function formatApaAuthor(author) {
  const family = safeText(author?.family || author?.last || "");
  const given = safeText(author?.given || author?.first || "");
  if (!family && !given) return "";
  if (!family) return given;
  const ini = initial(given);
  return ini ? `${family}, ${ini}` : family;
}

function formatApaAuthorList(authors) {
  if (!Array.isArray(authors) || authors.length === 0) {
    return "";
  }
  const formatted = authors
    .map(formatApaAuthor)
    .filter(Boolean);
  if (formatted.length === 0) {
    return "";
  }
  if (formatted.length === 1) {
    return formatted[0];
  }
  if (formatted.length <= 20) {
    return `${formatted.slice(0, -1).join(", ")}, & ${formatted[formatted.length - 1]}`;
  }
  const firstNineteen = formatted.slice(0, 19).join(", ");
  const last = formatted[formatted.length - 1];
  return `${firstNineteen}, ... ${last}`;
}

function formatApaInText(source) {
  const authors = source.authors || [];
  const year = source.year || "n.d.";
  if (authors.length === 1) return `(${authors[0].last || authors[0].family || authors[0].name}, ${year})`;
  if (authors.length === 2) return `(${authors[0].last || authors[0].family || authors[0].name} & ${authors[1].last || authors[1].family || authors[1].name}, ${year})`;
  if (authors.length > 2) return `(${authors[0].last || authors[0].family || authors[0].name} et al., ${year})`;
  const title = safeText(source.title) || "Untitled source";
  const standalone = ["book", "report", "monograph", "manual"].some((t) => safeText(source.type).toLowerCase().includes(t));
  return standalone ? `(${title}, ${year})` : `("${title}", ${year})`;
}

function isJournalArticle(source) { return safeText(source.type).toLowerCase() === "journal-article"; }
function isBook(source) { return ["book", "monograph", "reference-book"].includes(safeText(source.type).toLowerCase()); }
function isBookChapter(source) { return ["book-chapter", "chapter"].includes(safeText(source.type).toLowerCase()); }
function isReport(source) { return safeText(source.type).toLowerCase().includes("report"); }
function apaYear(source) {
  if (isJournalArticle(source) || isBook(source) || isBookChapter(source) || isReport(source)) return source.year ? `(${source.year}).` : "(n.d.).";
  const parts = source.dateParts || [];
  if (source.year && parts.length >= 3) {
    const month = new Date(Date.UTC(parts[0], parts[1]-1, parts[2])).toLocaleString("en-US", {month:"long", timeZone:"UTC"});
    return `(${source.year}, ${month} ${parts[2]}).`;
  }
  if (source.year && parts.length >= 2) {
    const month = new Date(Date.UTC(parts[0], parts[1]-1, 1)).toLocaleString("en-US", {month:"long", timeZone:"UTC"});
    return `(${source.year}, ${month}).`;
  }
  return source.year ? `(${source.year}).` : "(n.d.).";
}
function formatApaEditorList(editors) {
  if (!Array.isArray(editors) || !editors.length) return "";
  const names = editors.map((editor) => `${initial(editor.given || editor.first || "")} ${safeText(editor.family || editor.last || editor.name)}`.trim()).filter(Boolean);
  if (names.length === 1) return names[0];
  if (names.length <= 20) return `${names.slice(0, -1).join(", ")} & ${names[names.length - 1]}`;
  return `${names.slice(0, 19).join(", ")}, ... ${names[names.length - 1]}`;
}

function publisherPart(source) {
  const publisher = safeText(source.publisher);
  if (!publisher) return "";
  const authorNames = [formatApaAuthorList(source.authors), ...(source.authors || []).map(a => safeText(a.name || `${a.family || a.last || ""} ${a.given || a.first || ""}`))].map(v => v.toLowerCase());
  return authorNames.includes(publisher.toLowerCase()) ? "" : `${publisher}.`;
}

function formatApaReference(source) {
  const author = formatApaAuthorList(source.authors) || source.publisher || "Unknown author";
  const year = apaYear(source), title = safeText(source.title);
  const locator = source.doi ? `https://doi.org/${source.doi}` : safeText(source.url);
  if (isJournalArticle(source)) {
    const journal = safeText(source.containerTitle), vol = safeText(source.volume), issue = safeText(source.issue), pages = safeText(source.page);
    return [author, year, `${title}.`, journal ? `${journal},` : "", vol ? `${vol}${issue ? `(${issue})` : ""},` : "", pages ? `${pages}.` : "", locator].filter(Boolean).join(" ").replace(/,\s*\./g,".").replace(/\s+/g," ").trim();
  }
  if (isBook(source)) return [author,year,`${title}${source.edition ? ` (${source.edition} ed.)` : ""}.`,publisherPart(source),locator].filter(Boolean).join(" ").replace(/\s+/g," ").trim();
  if (isBookChapter(source)) {
    const editors = formatApaEditorList(source.editors || []);
    const editorPart = editors ? `In ${editors} (Eds.), ${source.containerTitle || ""}${source.page ? ` (pp. ${source.page})` : ""}.` : (source.containerTitle ? `In ${source.containerTitle}.` : "");
    return [author,year,`${title}.`,editorPart,publisherPart(source),locator].filter(Boolean).join(" ").replace(/\s+/g," ").trim();
  }
  if (isReport(source)) return [author,year,`${title}.`,publisherPart(source),locator].filter(Boolean).join(" ").replace(/\s+/g," ").trim();
  return [author,year,`${title}.`,source.containerTitle ? `${source.containerTitle}.` : "",source.publisher ? `${source.publisher}.` : "",locator].filter(Boolean).join(" ").replace(/\s+/g," ").trim();
}
function escapeHtml(value) { return String(value || "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;"); }
function formatApaReferenceHtml(source) {
  const author=escapeHtml(formatApaAuthorList(source.authors)||source.publisher||"Unknown author"), year=escapeHtml(apaYear(source)), title=escapeHtml(source.title||"");
  const locator=source.doi ? `https://doi.org/${escapeHtml(source.doi)}` : escapeHtml(source.url||"");
  const link=locator ? ` <a href="${locator}">${locator}</a>` : "";
  if (isJournalArticle(source)) return `${author} ${year} ${title}. <i>${escapeHtml(source.containerTitle||"")}</i>${source.volume?`, <i>${escapeHtml(source.volume)}</i>`:""}${source.issue?`(${escapeHtml(source.issue)})`:""}${source.page?`, ${escapeHtml(source.page)}`:""}.${link}`;
  if (isBook(source)) return `${author} ${year} <i>${title}${source.edition ? ` (${escapeHtml(source.edition)} ed.)` : ""}</i>.${publisherPart(source)?` ${escapeHtml(publisherPart(source))}`:""}${link}`;
  if (isBookChapter(source)) {
    const editors = escapeHtml(formatApaEditorList(source.editors || []));
    const bookPart = source.containerTitle ? ` In ${editors ? `${editors} (Eds.), ` : ""}<i>${escapeHtml(source.containerTitle)}</i>${source.page ? ` (pp. ${escapeHtml(source.page)})` : ""}.` : "";
    return `${author} ${year} ${title}.${bookPart}${publisherPart(source)?` ${escapeHtml(publisherPart(source))}`:""}${link}`;
  }
  if (isReport(source)) return `${author} ${year} <i>${title}</i>.${publisherPart(source)?` ${escapeHtml(publisherPart(source))}`:""}${link}`;
  return `${author} ${year} <i>${title}</i>.${source.containerTitle?` ${escapeHtml(source.containerTitle)}.`:""}${source.publisher?` ${escapeHtml(source.publisher)}.`:""}${link}`;
}

function mapSourceType(type) {
  const normalized = safeText(type).toLowerCase();
  if (normalized.includes("journal")) return "JournalArticle";
  if (normalized.includes("chapter")) return "BookSection";
  if (normalized === "book" || normalized === "monograph") return "Book";
  if (normalized.includes("proceedings")) return "ConferenceProceedings";
  if (normalized.includes("report")) return "Report";
  return "Misc";
}

function toWordSourceXml(source) {
  const peopleXml = (source.authors || [])
    .map((author) => {
      const first = escapeXml(author.first || author.given || "");
      const last = escapeXml(author.last || author.family || author.name || "");
      if (!first && !last) return "";
      return `<b:Person><b:Last>${last}</b:Last><b:First>${first}</b:First></b:Person>`;
    })
    .filter(Boolean)
    .join("");

  const authorBlock = peopleXml
    ? `<b:Author><b:Author><b:NameList>${peopleXml}</b:NameList></b:Author></b:Author>`
    : "";

  const guid = randomGuid();
  const tag = escapeXml(source.tag || buildSourceTag(source));
  const title = escapeXml(source.title || "");
  const year = escapeXml(source.year || "");
  const journal = escapeXml(source.containerTitle || "");
  const publisher = escapeXml(source.publisher || "");
  const url = escapeXml(source.url || "");
  const doi = escapeXml(source.doi || "");
  const sourceType = mapSourceType(source.type);
  const volume = escapeXml(source.volume || ""), issue = escapeXml(source.issue || ""), pages = escapeXml(source.page || "");

  return [
    '<b:Source xmlns:b="http://schemas.microsoft.com/office/word/2004/10/bibliography">',
    `<b:Tag>${tag}</b:Tag>`,
    `<b:SourceType>${sourceType}</b:SourceType>`,
    `<b:Guid>{${guid}}</b:Guid>`,
    "<b:LCID>1033</b:LCID>",
    authorBlock,
    title ? `<b:Title>${title}</b:Title>` : "",
    year ? `<b:Year>${year}</b:Year>` : "",
    journal ? `<b:JournalName>${journal}</b:JournalName>` : "",
    volume ? `<b:Volume>${volume}</b:Volume>` : "",
    issue ? `<b:Issue>${issue}</b:Issue>` : "",
    pages ? `<b:Pages>${pages}</b:Pages>` : "",
    publisher ? `<b:Publisher>${publisher}</b:Publisher>` : "",
    doi ? `<b:DOI>${doi}</b:DOI>` : "",
    url ? `<b:URL>${url}</b:URL>` : "",
    "</b:Source>"
  ].join("");
}

function setBusy(isBusy) {
  [
    ui.btnLoadSelection,
    ui.btnParaphrase,
    ui.btnSearchSources,
    ui.btnClearResults,
    ui.btnInsertCitation,
    ui.btnInsertBibliography
  ].forEach((button) => {
    button.disabled = isBusy;
  });
}

function updateProviderVisibility() {
  const provider = ui.paraphraseProvider.value;
  const etdpField = $("field-etdp-url");
  const geminiModelField = $("field-gemini-model");
  const geminiKeyField = $("field-gemini-key");
  const openaiModelField = $("field-openai-model");
  const openaiKeyField = $("field-openai-key");

  if (etdpField) etdpField.style.display = provider === "etdp" ? "block" : "none";
  if (geminiModelField) geminiModelField.style.display = provider === "gemini" ? "block" : "none";
  if (geminiKeyField) geminiKeyField.style.display = provider === "gemini" ? "block" : "none";
  if (openaiModelField) openaiModelField.style.display = provider === "openai" ? "block" : "none";
  if (openaiKeyField) openaiKeyField.style.display = provider === "openai" ? "block" : "none";
}

function saveUiPreferences() {
  localStorage.setItem(STORAGE_KEY_PROVIDER, ui.paraphraseProvider.value);
  localStorage.setItem(STORAGE_KEY_ETDP_URL, ui.etdpUrl.value.trim());
  localStorage.setItem(STORAGE_KEY_GEMINI_MODEL, ui.geminiModel.value.trim());
  localStorage.setItem(STORAGE_KEY_GEMINI_KEY, ui.geminiKey.value.trim());
  localStorage.setItem(STORAGE_KEY_OPENAI_MODEL, ui.openaiModel.value.trim());
  localStorage.setItem(STORAGE_KEY_OPENAI_KEY, ui.openaiKey.value.trim());
  updateProviderVisibility();
}

function loadUiPreferences() {
  const provider = localStorage.getItem(STORAGE_KEY_PROVIDER);
  const etdpUrl = localStorage.getItem(STORAGE_KEY_ETDP_URL);
  const geminiModel = localStorage.getItem(STORAGE_KEY_GEMINI_MODEL);
  const geminiKey = localStorage.getItem(STORAGE_KEY_GEMINI_KEY);
  const openaiModel = localStorage.getItem(STORAGE_KEY_OPENAI_MODEL);
  const openaiKey = localStorage.getItem(STORAGE_KEY_OPENAI_KEY);

  if (provider) ui.paraphraseProvider.value = provider;
  if (etdpUrl) {
    // The old 5299 service was removed from this checkout. The add-in now owns
    // its local Gemma bridge on the same HTTPS origin as the task pane.
    ui.etdpUrl.value = etdpUrl === "http://127.0.0.1:5299" ? window.location.origin : etdpUrl;
  }
  if (geminiModel) ui.geminiModel.value = geminiModel;
  if (geminiKey) ui.geminiKey.value = geminiKey;
  if (openaiModel) ui.openaiModel.value = openaiModel;
  if (openaiKey) ui.openaiKey.value = openaiKey;
  updateProviderVisibility();
}

async function loadProviderConfig() {
  try {
    const response = await fetch(`${window.location.origin}/api/provider-config`, { cache: "no-store" });
    if (!response.ok) return;
    const config = await response.json();
    if (!config.localGemmaEnabled) {
      if (localStorage.getItem(STORAGE_KEY_PROVIDER) === "etdp") {
        localStorage.removeItem(STORAGE_KEY_PROVIDER);
      }
      return;
    }

    if (!Array.from(ui.paraphraseProvider.options).some((option) => option.value === "etdp")) {
      const option = document.createElement("option");
      option.value = "etdp";
      option.textContent = `Local Gemma 4:${safeText(config.localGemmaVariant) || "12B"} (Personal)`;
      ui.paraphraseProvider.insertBefore(option, ui.paraphraseProvider.firstChild);
    }
    if (!localStorage.getItem(STORAGE_KEY_PROVIDER)) {
      ui.paraphraseProvider.value = "etdp";
    }
  } catch {
    // The API-only MSIX distribution may not expose a local provider endpoint.
  }
}

function loadSourcesFromDocumentSettings() {
  const stored = Office.context.document.settings.get(SETTINGS_KEY_SOURCES);
  if (Array.isArray(stored)) {
    state.sources = stored;
  } else {
    state.sources = [];
  }
  state.selectedSourceIndex = state.sources.length > 0 ? 0 : -1;
  const cited = Office.context.document.settings.get(SETTINGS_KEY_CITED);
  state.citedSourceIds = Array.isArray(cited) ? cited : [];
  state.visibleSourceIds = state.sources.map((source) => source.id);
  renderSources();
}

function saveSourcesToDocumentSettings() {
  Office.context.document.settings.set(SETTINGS_KEY_SOURCES, state.sources);
  Office.context.document.settings.set(SETTINGS_KEY_CITED, state.citedSourceIds);
  return new Promise((resolve, reject) => {
    Office.context.document.settings.saveAsync((result) => {
      if (result.status === Office.AsyncResultStatus.Succeeded) {
        resolve();
      } else {
        reject(new Error(result.error?.message || "Failed saving Word document settings."));
      }
    });
  });
}

function addOrUpdateSource(source) {
  const key = source.doi || source.url || source.title;
  if (!key) {
    return;
  }
  const index = state.sources.findIndex((existing) => {
    const existingKey = existing.doi || existing.url || existing.title;
    return existingKey === key;
  });

  if (index >= 0) {
    const existing = state.sources[index];
    state.sources[index] = { ...existing, ...source, id: existing.id, tag: existing.tag || source.tag };
    state.selectedSourceIndex = index;
    return existing.id;
  }
  state.sources.push(source);
  state.selectedSourceIndex = state.sources.length - 1;
  return source.id;
}

function renderSources() {
  ui.sourceResults.innerHTML = "";
  if (!state.visibleSourceIds.length) {
    ui.sourceResults.innerHTML = "<div class='source-meta'>No results displayed. Search again to load sources.</div>";
    return;
  }

  state.sources.forEach((source, index) => {
    if (state.visibleSourceIds.length && !state.visibleSourceIds.includes(source.id)) return;
    if (!state.visibleSourceIds.length) return;
    const wrapper = document.createElement("div");
    wrapper.className = "source-item";

    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = "sourcePick";
    radio.setAttribute("aria-label", `Select ${source.title || "source"} for citation`);
    radio.checked = index === state.selectedSourceIndex;
    radio.addEventListener("change", () => {
      state.selectedSourceIndex = index;
      renderSources();
    });

    const title = document.createElement("div");
    title.className = "source-title";
    title.textContent = source.title || "Untitled source";

    const selector = document.createElement("label");
    selector.className = "source-select-label";
    selector.textContent = " Select for citation";
    selector.prepend(radio);

    const meta = document.createElement("div");
    meta.className = "source-meta";
    meta.textContent = `${source.containerTitle || source.publisher || "Unknown venue"} | ${source.year || "n.d."}`;

    const citation = document.createElement("div");
    citation.className = "source-citation";
    citation.textContent = formatApaReference(source);

    const link = document.createElement("a");
    link.className = "source-link";
    link.href = source.url || `https://doi.org/${source.doi}`;
    link.target = "_blank";
    link.rel = "noopener";
    link.textContent = "Open original source";

    wrapper.appendChild(selector);
    wrapper.appendChild(title);
    wrapper.appendChild(meta);
    wrapper.appendChild(citation);
    if (link.href && link.href !== window.location.href) wrapper.appendChild(link);
    ui.sourceResults.appendChild(wrapper);
  });
}

function selectedSource() {
  if (state.selectedSourceIndex < 0 || state.selectedSourceIndex >= state.sources.length) {
    return null;
  }
  return state.sources[state.selectedSourceIndex];
}

async function getSelectedWordText() {
  return Word.run(async (context) => {
    const selection = context.document.getSelection();
    selection.load("text");
    await context.sync();
    return selection.text || "";
  });
}

async function replaceSelectedWordText(newText) {
  return Word.run(async (context) => {
    const selection = context.document.getSelection();
    const replaced = selection.insertText(newText, Word.InsertLocation.replace);
    replaced.select();
    await context.sync();
  });
}

async function appendTextAtCursor(text) {
  return Word.run(async (context) => {
    const selection = context.document.getSelection();
    selection.insertText(text, Word.InsertLocation.end);
    await context.sync();
  });
}

async function insertReferenceSectionFromState() {
  const cited = state.sources.filter((source) => state.citedSourceIds.includes(source.id));
  if (!cited.length) throw new Error("No sources cited by this add-in are recorded. Insert a citation first.");
  const sorted = cited.slice().sort((a,b) => safeText(a.authors?.[0]?.last || a.publisher || a.title).localeCompare(safeText(b.authors?.[0]?.last || b.publisher || b.title), "en", {sensitivity:"base"}));
  return Word.run(async (context) => {
    const body=context.document.body;
    body.insertBreak(Word.BreakType.page, Word.InsertLocation.end);
    const html=`<p style="text-align:center;font-weight:bold;line-height:2;margin:0;">References</p>${sorted.map(source=>`<p style="margin-left:0.5in;text-indent:-0.5in;line-height:2;">${formatApaReferenceHtml(source)}</p>`).join("")}`;
    body.insertHtml(html, Word.InsertLocation.end);
    await context.sync();
  });
}

function supportsWordApi(minVersion) {
  return Office.context.requirements.isSetSupported("WordApi", minVersion);
}

function supportsWordApiDesktop(minVersion) {
  return Office.context.requirements.isSetSupported("WordApiDesktop", minVersion);
}

async function addSourceToWordReferenceManager(source) {
  if (!supportsWordApiDesktop("1.3")) throw new Error("WordApiDesktop 1.3 is not supported in this Word client.");
  const xml=toWordSourceXml(source);
  return Word.run(async (context) => {
    const documentSources = context.document.bibliography.sources;
    documentSources.load("items/tag");
    await context.sync();
    if (!documentSources.items.some((item) => item.tag === source.tag)) {
      documentSources.add(xml);
      await context.sync();
    }
    try {
      const masterSources = context.application.bibliography.sources;
      masterSources.load("items/tag");
      await context.sync();
      if (!masterSources.items.some((item) => item.tag === source.tag)) {
        masterSources.add(xml);
        await context.sync();
      }
    } catch (e) { /* current-document source is already registered */ }
  });
}

async function insertCitationField(tag, fallbackCitationText) {
  if (!supportsWordApi("1.5")) throw new Error("WordApi 1.5 fields are not supported in this Word client.");
  return Word.run(async (context) => {
    const selection = context.document.getSelection();
    // Word expects the source tag as the field instruction (CITATION <Tag>).
    const field = selection.insertField(Word.InsertLocation.end, Word.FieldType.citation, tag, true);
    field.load("code,type");
    await context.sync();
    const code = safeText(field.code).toLowerCase();
    const isCitationField = field.type === Word.FieldType.citation && code.includes(tag.toLowerCase());
    if (!isCitationField) {
      field.delete();
      selection.insertText(` ${fallbackCitationText}`, Word.InsertLocation.end);
      await context.sync();
      return { insertedField: false, fallbackUsed: true, fieldCode: code };
    }
    return { insertedField: true, fallbackUsed: false, fieldCode: code };
  });
}


async function callParaphraseProvider(text) {
  const provider = ui.paraphraseProvider.value;
  if (provider === "none") {
    throw new Error("No paraphrase provider selected.");
  }

  if (provider === "etdp") {
    const baseUrl = ui.etdpUrl.value.trim().replace(/\/$/, "");
    const payload = {
      text,
      style: "academic",
      preserveTerminology: true
    };
    const response = await fetch(`${baseUrl}/api/LearnerGuide/paraphrase`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    if (!response.ok) {
      const detail = await response.text();
      throw new Error(`ETDP paraphrase failed (${response.status}): ${detail.slice(0, 240)}`);
    }
    const data = await response.json();
    return safeText(data.paraphrased) || text;
  }

  const key = ui.geminiKey.value.trim();
  if (provider === "gemini") {
    if (!key) throw new Error("Google Gemini API key is empty. Copy the key from Google AI Studio and paste it here.");
    const model = ui.geminiModel.value.trim() || "gemini-2.5-flash";
    const url = `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent`;
    const payload = {
      contents: [{ parts: [{ text: "Paraphrase the following text into clear, academic, and outcomes-based educational prose. Preserve all technical terminology, occupational context, and meaning. Return only the paraphrased paragraph without introductory or concluding conversational text:\n\n" + text }] }],
      generationConfig: { temperature: 0.3 }
    };
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "x-goog-api-key": key },
      body: JSON.stringify(payload)
    });
    if (!response.ok) {
      const detail = await response.text();
      throw new Error(`Google Gemini paraphrase failed (${response.status}): ${detail.slice(0, 240)}`);
    }
    const data = await response.json();
    const output = data?.candidates?.[0]?.content?.parts?.[0]?.text;
    return safeText(output) || text;
  }

  const openAiKey = ui.openaiKey.value.trim();
  if (!openAiKey) throw new Error("OpenAI API key is empty. Paste a valid OpenAI API key here.");
  const openAiModel = ui.openaiModel.value.trim() || "gpt-4.1-mini";
  const response = await fetch("https://api.openai.com/v1/responses", {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${openAiKey}` },
    body: JSON.stringify({
      model: openAiModel,
      store: false,
      instructions: "Paraphrase text into clear academic prose. Preserve technical terminology, occupational context, citations, and meaning. Return only the paraphrased text.",
      input: text
    })
  });
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(`OpenAI paraphrase failed (${response.status}): ${detail.slice(0, 240)}`);
  }
  const data = await response.json();
  const output = data?.output_text || data?.output?.flatMap((item) => item.content || []).map((item) => item.text || "").join(" ");
  return safeText(output) || text;
}

async function searchCrossrefSources(query) {
  const cleaned = safeText(query).slice(0, 500);
  if (!cleaned) {
    throw new Error("No query text found for source search.");
  }

  const stopWords = new Set("a an and are as at be by for from in into is it of on or that the their this to with within after before between during including toward towards was were will can may more less not only other over supported through these those used using".split(" "));
  const shortQuery = cleaned
    .toLowerCase()
    .replace(/[^a-z0-9\s-]/g, " ")
    .split(/\s+/)
    .filter((word) => word.length > 3 && !stopWords.has(word))
    .slice(0, 18)
    .join(" ");
  const queries = [cleaned, shortQuery].filter((value, index, values) => value && values.indexOf(value) === index);
  let lastItems = [];

  for (const searchQuery of queries) {
    const url = new URL("https://api.crossref.org/works");
    url.searchParams.set("rows", "12");
    url.searchParams.set("query.bibliographic", searchQuery);
    url.searchParams.set("select", "DOI,title,author,editor,issued,published,published-print,published-online,container-title,publisher,URL,type,volume,issue,page,article-number,edition");

    const response = await fetch(url.toString());
    if (!response.ok) {
      const detail = await response.text();
      throw new Error(`Source search failed (${response.status}). Check your internet connection or try again with a shorter selection. ${detail.slice(0, 180)}`);
    }
    const data = await response.json();
    const items = data?.message?.items;
    if (Array.isArray(items)) {
      lastItems = items;
      if (items.length) break;
    }
  }

  return lastItems
    .map(toSourceModel)
    .filter((source) => source.title);
}

async function handleLoadSelection() {
  setBusy(true);
  try {
    saveUiPreferences();
    const selected = await getSelectedWordText();
    ui.selectionText.value = selected;
    logStatus(selected ? "Loaded selected text from Word." : "Selection is empty.");
  } catch (error) {
    logStatus(error.message);
  } finally {
    setBusy(false);
  }
}

async function handleParaphrase() {
  setBusy(true);
  try {
    saveUiPreferences();
    const original = safeText(await getSelectedWordText()) || safeText(ui.selectionText.value);
    if (!original) {
      throw new Error("Select or load text first.");
    }
    const paraphrased = await callParaphraseProvider(original);
    ui.selectionText.value = paraphrased;
    await replaceSelectedWordText(paraphrased);
    logStatus("Paraphrased the selection. Choose Search Sources separately to find evidence for it.");
  } catch (error) {
    logStatus(error.message);
  } finally {
    setBusy(false);
  }
}

function handleClearResults() {
  state.visibleSourceIds = [];
  state.selectedSourceIndex = -1;
  renderSources();
  logStatus("Search results cleared from the panel. Saved document sources and citations were not deleted.");
}

function openWindowsUninstall() {
  logStatus("Opening Windows Installed apps. Select ETDP APA 7 Research Assistant, then choose Uninstall.");
  try {
    window.location.href = "ms-settings:appsfeatures";
  } catch (error) {
    logStatus("Windows Settings could not be opened automatically. Open Settings > Apps > Installed apps and search for ETDP APA 7 Research Assistant.");
  }
}

async function handleSearchSources() {
  setBusy(true);
  try {
    const query = safeText(ui.selectionText.value) || safeText(await getSelectedWordText());
    if (!query) {
      throw new Error("Select text first to search relevant sources.");
    }
    const found = await searchCrossrefSources(query);
    if (!found.length) {
      logStatus("No source records found. Try a shorter, more specific highlighted passage and search again.");
      return;
    }
    const visibleIds = found.map(addOrUpdateSource);
    state.visibleSourceIds = visibleIds;
    await saveSourcesToDocumentSettings();
    renderSources();
    logStatus(`Loaded ${found.length} sources from Crossref and saved to document settings.`);
  } catch (error) {
    logStatus(error.message);
  } finally {
    setBusy(false);
  }
}

async function handleInsertCitation() {
  setBusy(true);
  try {
    const source = selectedSource();
    if (!source) {
      throw new Error("Select a source first.");
    }

    if (!source.tag) {
      source.tag = buildSourceTag(source, randomGuid().slice(0, 4));
    }
    addOrUpdateSource(source);
    await saveSourcesToDocumentSettings();
    renderSources();

    let referenceManagerSynced = false;
    try {
      await addSourceToWordReferenceManager(source);
      referenceManagerSynced = true;
      logStatus(`Added source '${source.tag}' to Word Reference Manager.`);
    } catch (managerError) {
      logStatus(`Reference Manager sync skipped: ${managerError.message}`);
    }

    const plainTextCitation = formatApaInText(source);

    if (referenceManagerSynced && supportsWordApi("1.5")) {
      try {
        const fieldResult = await insertCitationField(source.tag, plainTextCitation);
        if (fieldResult.insertedField) {
          if (!state.citedSourceIds.includes(source.id)) state.citedSourceIds.push(source.id);
          await saveSourcesToDocumentSettings();
          logStatus("Inserted citation field.");
        } else {
          if (!state.citedSourceIds.includes(source.id)) state.citedSourceIds.push(source.id);
          await saveSourcesToDocumentSettings();
          logStatus("Word citation field could not be resolved. Inserted APA in-text citation as plain text.");
        }
        return;
      } catch (fieldError) {
        logStatus(`Citation field insert unavailable: ${fieldError.message}`);
      }
    }

    await appendTextAtCursor(` ${plainTextCitation}`);
    if (!state.citedSourceIds.includes(source.id)) state.citedSourceIds.push(source.id);
    await saveSourcesToDocumentSettings();
    logStatus("Inserted APA 7 in-text citation at the end of the selected text.");
  } catch (error) {
    logStatus(error.message);
  } finally {
    setBusy(false);
  }
}

async function handleSyncAllSourcesToWord() {
  setBusy(true);
  try {
    if (!state.sources.length) {
      throw new Error("No sources loaded to sync.");
    }
    let okCount = 0;
    for (const source of state.sources) {
      if (!source.tag) {
        source.tag = buildSourceTag(source, randomGuid().slice(0, 4));
      }
      try {
        await addSourceToWordReferenceManager(source);
        okCount += 1;
      } catch {
        // Continue best-effort sync.
      }
    }
    await saveSourcesToDocumentSettings();
    renderSources();
    logStatus(`Word Reference Manager sync complete: ${okCount}/${state.sources.length} sources registered or already present.`);
  } catch (error) {
    logStatus(error.message);
  } finally {
    setBusy(false);
  }
}

async function handleInsertBibliography() {
  setBusy(true);
  try {
    if (!state.citedSourceIds.length) throw new Error("No cited sources are recorded yet. Insert a citation first.");
    await insertReferenceSectionFromState();
    logStatus("Inserted APA 7 References section from sources cited with this add-in. The section is formatted as a static Word list.");
  } catch (error) {
    logStatus(error.message);
  } finally {
    setBusy(false);
  }
}

function wireEvents() {
  ui.btnLoadSelection.addEventListener("click", handleLoadSelection);
  ui.btnParaphrase.addEventListener("click", handleParaphrase);
  ui.btnSearchSources.addEventListener("click", handleSearchSources);
  ui.btnClearResults.addEventListener("click", handleClearResults);
  ui.btnInsertCitation.addEventListener("click", handleInsertCitation);
  ui.btnInsertBibliography.addEventListener("click", handleInsertBibliography);

  ui.paraphraseProvider.addEventListener("change", () => {
    saveUiPreferences();
    updateProviderVisibility();
  });
  ui.etdpUrl.addEventListener("change", saveUiPreferences);
  ui.geminiModel.addEventListener("change", saveUiPreferences);
  ui.geminiKey.addEventListener("change", saveUiPreferences);
  ui.openaiModel.addEventListener("change", saveUiPreferences);
  ui.openaiKey.addEventListener("change", saveUiPreferences);
}

Office.onReady(async (info) => {
  if (info.host !== Office.HostType.Word) {
    return;
  }

  ui = {
    btnLoadSelection: $("btn-load-selection"),
    btnParaphrase: $("btn-paraphrase"),
    btnSearchSources: $("btn-search-sources"),
    btnClearResults: $("btn-clear-results"),
    btnInsertCitation: $("btn-insert-citation"),
    btnInsertBibliography: $("btn-insert-bibliography"),
    btnUninstallApp: $("btn-uninstall-app"),
    selectionText: $("selection-text"),
    sourceResults: $("source-results"),
    status: $("status"),
    paraphraseProvider: $("paraphrase-provider"),
    etdpUrl: $("etdp-url"),
    geminiModel: $("gemini-model"),
    geminiKey: $("gemini-key"),
    openaiModel: $("openai-model"),
    openaiKey: $("openai-key")
  };

  await loadProviderConfig();
  loadUiPreferences();
  loadSourcesFromDocumentSettings();
  wireEvents();

  ui.btnUninstallApp.addEventListener("click", openWindowsUninstall);

  logStatus("Word add-in initialized.");
  logStatus(`WordApi 1.5 fields: ${supportsWordApi("1.5") ? "available" : "not available"}`);
  logStatus(`WordApiDesktop 1.3 bibliography: ${supportsWordApiDesktop("1.3") ? "available" : "not available"}`);
});
