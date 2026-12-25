/* eslint-disable no-console */
"use strict";

const fs = require("fs");
const https = require("https");
const path = require("path");
const { spawn } = require("child_process");
const { getHttpsServerOptions } = require("office-addin-dev-certs");

const PORT = Number(process.env.PORT || 3000);
const ROOT = path.join(__dirname, "web");
const LOOPBACK_HOSTS = ["127.0.0.1", "::1"];
const GEMMA_HOST = process.env.ETDP_GEMMA_HOST || "127.0.0.1";
const GEMMA_PORT = Number(process.env.ETDP_GEMMA_PORT || 8104);
const GEMMA_VARIANT = String(process.env.ETDP_GEMMA_VARIANT || "12B").toUpperCase();
const SENTINARI_ROOT = process.env.SENTINARI_ROOT || path.resolve(__dirname, "..");
const GEMMA_SERVER = process.env.ETDP_GEMMA_SERVER || path.join(SENTINARI_ROOT, "llama_server", "llama-server.exe");
const GEMMA_DEFAULTS = GEMMA_VARIANT === "26B"
  ? {
      model: path.join(SENTINARI_ROOT, "Gemma", "gemma-4-26B-A4B-it-qat-q4_0-gguf", "gemma-4-26B_q4_0-it.gguf"),
      mmproj: path.join(SENTINARI_ROOT, "Gemma", "gemma-4-26B-A4B-it-qat-q4_0-gguf", "gemma-4-26B-it-mmproj.gguf")
    }
  : {
      model: path.join(SENTINARI_ROOT, "Gemma", "gemma-4-12B-it-qat-q4_0-gguf", "gemma-4-12b-it-qat-q4_0.gguf"),
      mmproj: ""
    };
const GEMMA_MODEL = process.env.ETDP_GEMMA_MODEL || GEMMA_DEFAULTS.model;
const GEMMA_MMPROJ = process.env.ETDP_GEMMA_MMPROJ || GEMMA_DEFAULTS.mmproj;
const GEMMA_LOG = path.join(__dirname, `gemma-4-${GEMMA_VARIANT.toLowerCase()}b-server.log`);
const LOCAL_PROVIDER_ENABLED = process.env.ETDP_ENABLE_LOCAL_PROVIDER === "1";
let gemmaProcess = null;
let gemmaStartPromise = null;

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".svg": "image/svg+xml",
  ".ico": "image/x-icon",
  ".txt": "text/plain; charset=utf-8"
};

function getLocalPath(urlPath) {
  let relative = urlPath.split("?")[0];
  if (!relative || relative === "/") {
    relative = "/taskpane.html";
  }

  const target = path.normalize(path.join(ROOT, relative));
  if (!target.startsWith(ROOT)) {
    return null;
  }
  return target;
}

function sendFile(res, absolutePath) {
  fs.readFile(absolutePath, (err, buffer) => {
    if (err) {
      res.writeHead(404, { "Content-Type": "text/plain; charset=utf-8" });
      res.end("Not found");
      return;
    }
    const ext = path.extname(absolutePath).toLowerCase();
    const contentType = MIME[ext] || "application/octet-stream";
    res.writeHead(200, {
      "Content-Type": contentType,
      "Cache-Control": "no-cache"
    });
    res.end(buffer);
  });
}

function sendJson(res, statusCode, payload) {
  const body = JSON.stringify(payload);
  res.writeHead(statusCode, {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
    "Access-Control-Allow-Origin": "*"
  });
  res.end(body);
}

function readJsonBody(req) {
  return new Promise((resolve, reject) => {
    let body = "";
    req.setEncoding("utf8");
    req.on("data", (chunk) => {
      body += chunk;
      if (body.length > 1024 * 1024) {
        reject(new Error("Request body is too large."));
        req.destroy();
      }
    });
    req.on("end", () => {
      try {
        resolve(body ? JSON.parse(body) : {});
      } catch {
        reject(new Error("Request body must be valid JSON."));
      }
    });
    req.on("error", reject);
  });
}

function isGemmaHealthy() {
  return new Promise((resolve) => {
    const request = require("http").get(
      { hostname: GEMMA_HOST, port: GEMMA_PORT, path: "/health", timeout: 2000 },
      (response) => {
        let body = "";
        response.setEncoding("utf8");
        response.on("data", (chunk) => { body += chunk; });
        response.on("end", () => {
          try {
            resolve(response.statusCode === 200 && JSON.parse(body).status === "ok");
          } catch {
            resolve(false);
          }
        });
      }
    );
    request.on("timeout", () => request.destroy());
    request.on("error", () => resolve(false));
  });
}

async function ensureGemmaServer() {
  if (await isGemmaHealthy()) return;
  if (gemmaStartPromise) return gemmaStartPromise;

  gemmaStartPromise = (async () => {
    if (!fs.existsSync(GEMMA_SERVER)) throw new Error(`llama-server.exe not found: ${GEMMA_SERVER}`);
    if (!fs.existsSync(GEMMA_MODEL)) throw new Error(`Gemma 4:26B model not found: ${GEMMA_MODEL}`);
    if (GEMMA_MMPROJ && !fs.existsSync(GEMMA_MMPROJ)) throw new Error(`Gemma ${GEMMA_VARIANT} projector not found: ${GEMMA_MMPROJ}`);

    const log = fs.createWriteStream(GEMMA_LOG, { flags: "a" });
    const args = [
      "-m", GEMMA_MODEL,
      "--host", GEMMA_HOST,
      "--port", String(GEMMA_PORT),
      "-ngl", "99",
      "-c", "24576",
      "-np", "1",
      "-kvu",
      "-fa", "on",
      "-ctk", "q8_0",
      "-ctv", "q8_0",
      "--reasoning", "off"
    ];
    if (GEMMA_MMPROJ) args.splice(2, 0, "--mmproj", GEMMA_MMPROJ);
    gemmaProcess = spawn(GEMMA_SERVER, args, { cwd: path.dirname(GEMMA_SERVER), windowsHide: true });
    gemmaProcess.stdout.pipe(log);
    gemmaProcess.stderr.pipe(log);
    gemmaProcess.once("exit", () => { gemmaProcess = null; });

    const deadline = Date.now() + 180000;
    while (Date.now() < deadline) {
      if (await isGemmaHealthy()) return;
      if (gemmaProcess && gemmaProcess.exitCode !== null) {
        throw new Error(`Gemma server exited during startup. See ${GEMMA_LOG}`);
      }
      await new Promise((resolve) => setTimeout(resolve, 2000));
    }
    throw new Error(`Timed out starting Gemma 4:${GEMMA_VARIANT}. See ${GEMMA_LOG}`);
  })();

  try {
    await gemmaStartPromise;
  } finally {
    gemmaStartPromise = null;
  }
}

function postJson(url, payload, timeoutMs = 300000) {
  return new Promise((resolve, reject) => {
    const request = require("http").request(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      timeout: timeoutMs
    }, (response) => {
      let body = "";
      response.setEncoding("utf8");
      response.on("data", (chunk) => { body += chunk; });
      response.on("end", () => resolve({ statusCode: response.statusCode || 500, body }));
    });
    request.on("timeout", () => request.destroy(new Error("Gemma request timed out.")));
    request.on("error", reject);
    request.end(JSON.stringify(payload));
  });
}

async function paraphrase(text) {
  await ensureGemmaServer();
  const result = await postJson(`http://${GEMMA_HOST}:${GEMMA_PORT}/v1/chat/completions`, {
    model: path.basename(GEMMA_MODEL, path.extname(GEMMA_MODEL)),
    temperature: 0.3,
    max_tokens: 1200,
    messages: [
      { role: "system", content: "You paraphrase text into clear academic, outcomes-based educational prose. Preserve technical terminology, occupational context, citations, and meaning. Return only the paraphrased text." },
      { role: "user", content: text }
    ]
  });
  if (result.statusCode < 200 || result.statusCode >= 300) {
    throw new Error(`Gemma paraphrase failed (${result.statusCode}): ${result.body.slice(0, 240)}`);
  }
  const data = JSON.parse(result.body);
  const output = data?.choices?.[0]?.message?.content;
  if (!output || !String(output).trim()) throw new Error("Gemma returned an empty paraphrase.");
  return String(output).trim();
}

function createRequestHandler() {
  return async (req, res) => {
    if (req.method === "OPTIONS") {
      res.writeHead(204, { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "GET,POST,OPTIONS", "Access-Control-Allow-Headers": "Content-Type" });
      res.end();
      return;
    }
    if (req.method === "GET" && req.url === "/api/LearnerGuide/health") {
      sendJson(res, 200, { ok: true, provider: "local-gemma", enabled: LOCAL_PROVIDER_ENABLED, model: path.basename(GEMMA_MODEL), endpoint: `http://${GEMMA_HOST}:${GEMMA_PORT}/v1` });
      return;
    }
    if (req.method === "GET" && req.url === "/api/provider-config") {
      sendJson(res, 200, {
        localGemmaEnabled: LOCAL_PROVIDER_ENABLED,
        localGemmaModel: path.basename(GEMMA_MODEL),
        localGemmaVariant: GEMMA_VARIANT
      });
      return;
    }
    if (req.method === "POST" && req.url === "/api/LearnerGuide/paraphrase") {
      if (!LOCAL_PROVIDER_ENABLED) {
        sendJson(res, 404, { error: "The local Gemma provider is disabled for this distribution." });
        return;
      }
      try {
        const payload = await readJsonBody(req);
        const text = String(payload.text || "").trim();
        if (!text) {
          sendJson(res, 400, { error: "text is required" });
          return;
        }
        sendJson(res, 200, { paraphrased: await paraphrase(text), provider: "local-gemma", model: path.basename(GEMMA_MODEL) });
      } catch (error) {
        sendJson(res, 502, { error: error && error.message ? error.message : String(error) });
      }
      return;
    }
    const target = getLocalPath(req.url || "/");
    if (!target) {
      res.writeHead(400, { "Content-Type": "text/plain; charset=utf-8" });
      res.end("Bad request");
      return;
    }
    sendFile(res, target);
  };
}

function listenOnHost(httpsOptions, host, handler) {
  return new Promise((resolve, reject) => {
    const server = https.createServer(httpsOptions, handler);
    let settled = false;

    server.once("error", (error) => {
      if (settled) {
        return;
      }
      settled = true;
      reject({ error, host });
    });

    server.listen(PORT, host, () => {
      settled = true;
      resolve({ server, host });
    });
  });
}

async function start() {
  const httpsOptions = await getHttpsServerOptions();
  const handler = createRequestHandler();
  const listeners = [];
  const failures = [];

  for (const host of LOOPBACK_HOSTS) {
    try {
      listeners.push(await listenOnHost(httpsOptions, host, handler));
    } catch (entry) {
      failures.push(entry);
    }
  }

  if (!listeners.length) {
    const summary = failures
      .map((entry) => `${entry.host}: ${entry.error && entry.error.message ? entry.error.message : String(entry.error)}`)
      .join("; ");
    throw new Error(`Unable to bind add-in server on any loopback interface. ${summary}`);
  }

  console.log(`ETDP Word add-in server running at https://localhost:${PORT}`);
  console.log(`Loopback listeners: ${listeners.map((entry) => entry.host).join(", ")}`);
  if (failures.length) {
    console.warn(
      `Loopback listener warnings: ${failures
        .map((entry) => `${entry.host}: ${entry.error && entry.error.message ? entry.error.message : String(entry.error)}`)
        .join("; ")}`
    );
  }
  console.log("Manifest: " + path.join(__dirname, "manifest.xml"));
}

start().catch((error) => {
  console.error(error);
  process.exit(1);
});
