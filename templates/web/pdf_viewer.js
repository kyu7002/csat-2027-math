const pdfCache = (window.__kicePdfCache = window.__kicePdfCache || {});
const inflightBytesCache = (window.__csatPdfBytesInflight = window.__csatPdfBytesInflight || {});
const PDF_STORAGE_CACHE_NAME = "csat-official-pdf-v1";
let pdfjsPromise = null;

function resolveAssetUrl(basePath, rel) {
  const cleanRel = rel.replace(/^\/+/, "");
  if (typeof import.meta !== "undefined" && import.meta.url) {
    return new URL(`../${cleanRel}`, import.meta.url).href;
  }
  const cleanBase = (basePath || ".").replace(/\/+$/, "");
  const docRel = cleanBase === "." ? `./${cleanRel}` : `${cleanBase}/${cleanRel}`;
  return new URL(docRel, document.baseURI).href;
}

async function getPdfjsLib(basePath) {
  if (!pdfjsPromise) {
    const modUrl = resolveAssetUrl(basePath, "vendor/pdfjs/pdf.min.mjs");
    const workerUrl = resolveAssetUrl(basePath, "vendor/pdfjs/pdf.worker.min.mjs");
    pdfjsPromise = import(modUrl).then((lib) => {
      lib.GlobalWorkerOptions.workerSrc = workerUrl;
      return lib;
    });
  }
  return pdfjsPromise;
}

function hasPdfHeader(bytes) {
  return (
    bytes &&
    bytes.byteLength >= 5 &&
    bytes[0] === 0x25 &&
    bytes[1] === 0x50 &&
    bytes[2] === 0x44 &&
    bytes[3] === 0x46 &&
    bytes[4] === 0x2d
  );
}

async function fetchPdfBytesWithLocalCache(pdfUrl) {
  if (!inflightBytesCache[pdfUrl]) {
    inflightBytesCache[pdfUrl] = (async () => {
      let cacheStore = null;
      if (typeof window.caches !== "undefined" && window.caches && typeof window.caches.open === "function") {
        try {
          cacheStore = await window.caches.open(PDF_STORAGE_CACHE_NAME);
          const cachedResp = await cacheStore.match(pdfUrl);
          if (cachedResp && cachedResp.ok) {
            const cachedBuf = await cachedResp.arrayBuffer();
            const cachedBytes = new Uint8Array(cachedBuf);
            if (hasPdfHeader(cachedBytes)) {
              return cachedBuf;
            }
          }
        } catch {
          cacheStore = null;
        }
      }

      const resp = await fetch(pdfUrl, {
        mode: "cors",
        credentials: "omit",
        cache: "force-cache",
      });
      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status} for ${pdfUrl}`);
      }
      const buf = await resp.arrayBuffer();
      const view = new Uint8Array(buf);
      if (!hasPdfHeader(view)) {
        throw new Error(`Invalid PDF payload from ${pdfUrl}`);
      }

      if (cacheStore) {
        try {
          await cacheStore.put(
            pdfUrl,
            new Response(buf.slice(0), {
              status: 200,
              headers: { "Content-Type": "application/pdf" },
            })
          );
        } catch {
          // 용량 초과 또는 사생활 보호 모드 쓰기 제한은 무시하고 메모리 버퍼만 사용
        }
      }
      return buf;
    })().finally(() => {
      delete inflightBytesCache[pdfUrl];
    });
  }
  const sharedBuf = await inflightBytesCache[pdfUrl];
  // PDF.js Worker로 ArrayBuffer가 transfer(detach)되어도 원본이 보존되도록 복사본 전달
  return new Uint8Array(sharedBuf.slice(0));
}

async function getPdfDocument(pdfjsLib, pdfUrl, basePath) {
  if (!pdfCache[pdfUrl]) {
    const cMapUrl = resolveAssetUrl(basePath, "vendor/pdfjs/cmaps/");
    const standardFontDataUrl = resolveAssetUrl(basePath, "vendor/pdfjs/standard_fonts/");
    pdfCache[pdfUrl] = (async () => {
      const pdfBytes = await fetchPdfBytesWithLocalCache(pdfUrl);
      const loadingTask = pdfjsLib.getDocument({
        data: pdfBytes,
        cMapUrl,
        cMapPacked: true,
        standardFontDataUrl,
      });
      return await loadingTask.promise;
    })().catch((err) => {
      delete pdfCache[pdfUrl];
      throw err;
    });
  }
  return pdfCache[pdfUrl];
}

function detectInitialForm(config) {
  try {
    const params = new URLSearchParams(window.location.search);
    const qForm = params.get("form");
    if (qForm && config.forms && config.forms[qForm]) {
      return qForm;
    }
  } catch {
    // URLSearchParams 파싱 실패 무시
  }
  return "odd";
}

export function initPdfViewer(container) {
  const dataScript = container.querySelector("script.viewer-config");
  const formButtons = Array.from(container.querySelectorAll("[data-form-btn]"));
  const choiceLists = Array.from(container.querySelectorAll("[data-choices-form]"));
  const activeAnswerEl = document.querySelector("[data-active-form-answer]");

  let config = null;
  if (dataScript) {
    try {
      config = JSON.parse(dataScript.textContent || "{}");
    } catch {
      config = null;
    }
  }

  function syncChoicesAndAnswer(selectedForm) {
    for (const listEl of choiceLists) {
      const isTarget = listEl.dataset.choicesForm === selectedForm;
      listEl.hidden = !isTarget;
    }
    if (activeAnswerEl && config && config.forms && config.forms[selectedForm]) {
      const formMeta = config.forms[selectedForm];
      if (formMeta.answer_label) {
        const formKor = selectedForm === "even" ? "짝수형" : "홀수형";
        activeAnswerEl.textContent = `${formKor} 정답 ${formMeta.answer_label}`;
      }
    }
  }

  if (!config || !config.forms) {
    return;
  }

  const supportedModes = new Set(["kice_pdfjs_cors", "ebsi_pdfjs_cors", "form_pdfjs_cors"]);
  if (!supportedModes.has(config.mode)) {
    return;
  }

  const basePath = document.body.dataset.basePath || ".";
  const retryBtn = container.querySelector(".btn-retry-problem");
  const canvasWrap = container.querySelector(".viewer-canvas-wrap");
  const canvas = container.querySelector(".viewer-canvas");
  const statusEl = container.querySelector(".viewer-status");
  const statusTextEl = container.querySelector(".viewer-status-text") || statusEl;
  const directPageLink = container.querySelector(".viewer-direct-page-link");

  let activeForm = detectInitialForm(config);
  let currentRenderToken = 0;
  let activeRenderTask = null;

  function resolveFormPdfUrl(formName) {
    const meta = (config.forms || {})[formName];
    return (meta && meta.pdf_url) || config.pdf_url || "";
  }

  function updateFormUi(selectedForm) {
    for (const btn of formButtons) {
      const isMatch = btn.dataset.formBtn === selectedForm;
      btn.classList.toggle("active", isMatch);
      btn.setAttribute("aria-pressed", isMatch ? "true" : "false");
    }
    syncChoicesAndAnswer(selectedForm);

    const meta = (config.forms || {})[selectedForm];
    const targetPdfUrl = resolveFormPdfUrl(selectedForm);
    if (directPageLink && meta && targetPdfUrl) {
      const linkPage = meta.direct_page || meta.page;
      const displayPage = meta.form_page || linkPage;
      directPageLink.href = `${targetPdfUrl}#page=${linkPage}`;
      const formLabel = selectedForm === "even" ? "짝수형" : "홀수형";
      directPageLink.textContent = `원본 PDF ${formLabel} ${displayPage}쪽 ↗`;
    }
  }

  async function renderForm(formName) {
    const formMeta = (config.forms || {})[formName];
    const targetPdfUrl = resolveFormPdfUrl(formName);

    activeForm = formName;
    updateFormUi(formName);

    if (!formMeta || !targetPdfUrl || !Array.isArray(formMeta.bbox_pt) || formMeta.bbox_pt.length !== 4) {
      container.classList.remove("is-canvas-ready");
      if (canvas) {
        canvas.hidden = true;
        delete canvas.dataset.renderedForm;
      }
      if (canvasWrap) {
        canvasWrap.classList.remove("is-loaded");
        canvasWrap.classList.add("is-error");
      }
      if (statusEl && statusTextEl) {
        statusEl.hidden = false;
        statusTextEl.textContent = "이 화면에서 문제 이미지를 표시할 수 없습니다. 아래 원본 PDF를 열어 주세요.";
      }
      return;
    }

    const token = ++currentRenderToken;
    if (activeRenderTask) {
      try {
        activeRenderTask.cancel();
      } catch {
        // 취소된 이전 렌더 예외 무시
      }
      activeRenderTask = null;
    }

    container.classList.remove("is-canvas-ready");
    if (canvasWrap) {
      canvasWrap.hidden = false;
      canvasWrap.classList.remove("is-error");
    }
    if (retryBtn) {
      retryBtn.hidden = true;
    }
    if (statusEl && statusTextEl) {
      statusEl.hidden = false;
      statusTextEl.textContent = "문제 이미지를 불러오는 중…";
    }

    try {
      const pdfjsLib = await getPdfjsLib(basePath);
      const pdfDoc = await getPdfDocument(pdfjsLib, targetPdfUrl, basePath);
      if (token !== currentRenderToken) return;

      const page = await pdfDoc.getPage(Number(formMeta.page));
      if (token !== currentRenderToken) return;

      const [rawX0, rawY0, rawX1, rawY1] = formMeta.bbox_pt.map(Number);
      const pad = 6;
      const cx0 = Math.max(0, rawX0 - pad);
      const cy0 = Math.max(0, rawY0 - pad);
      const cx1 = rawX1 + pad;
      const cy1 = rawY1 + pad;
      const cropWidthPt = Math.max(10, cx1 - cx0);
      const cropHeightPt = Math.max(10, cy1 - cy0);

      const wrapWidth = canvasWrap ? canvasWrap.clientWidth : 480;
      const availWidth = Math.max(200, wrapWidth - 16);
      const maxCanvasHeight = window.innerWidth >= 960 ? 560 : Number.POSITIVE_INFINITY;
      const cssScale = Math.min(2.0, availWidth / cropWidthPt, maxCanvasHeight / cropHeightPt);
      const dpr = Math.min(window.devicePixelRatio || 1, 2.5);
      const renderScale = Math.max(1.5, cssScale * dpr);

      const viewport = page.getViewport({
        scale: renderScale,
        offsetX: -cx0 * renderScale,
        offsetY: -cy0 * renderScale,
      });

      canvas.width = Math.ceil(cropWidthPt * renderScale);
      canvas.height = Math.ceil(cropHeightPt * renderScale);
      canvas.style.width = `${Math.min(availWidth, Math.round(cropWidthPt * cssScale))}px`;
      canvas.style.height = "auto";
      canvas.hidden = false;

      const ctx = canvas.getContext("2d", { alpha: false });
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);

      const renderTask = page.render({
        canvasContext: ctx,
        viewport,
        background: "white",
      });
      activeRenderTask = renderTask;
      try {
        await renderTask.promise;
      } finally {
        if (activeRenderTask === renderTask) {
          activeRenderTask = null;
        }
      }

      if (token !== currentRenderToken) return;

      canvas.dataset.renderedForm = formName;
      canvas.dataset.renderedPage = String(formMeta.page);
      canvas.dataset.renderedSourcePage = String(formMeta.source_page || formMeta.page);
      container.classList.add("is-canvas-ready");
      if (canvasWrap) {
        canvasWrap.classList.add("is-loaded");
        canvasWrap.classList.remove("is-error");
      }
      if (statusEl) {
        statusEl.hidden = true;
      }
      if (retryBtn) {
        retryBtn.hidden = true;
      }
    } catch (err) {
      if (
        token !== currentRenderToken ||
        (err &&
          (err.name === "RenderingCancelledException" ||
            /Rendering cancelled/i.test(String(err.message || err))))
      ) {
        return;
      }
      container.classList.remove("is-canvas-ready");
      if (canvas) {
        canvas.hidden = true;
        delete canvas.dataset.renderedForm;
      }
      if (canvasWrap) {
        canvasWrap.classList.remove("is-loaded");
        canvasWrap.classList.add("is-error");
      }
      if (statusEl && statusTextEl) {
        statusEl.hidden = false;
        statusTextEl.textContent =
          "문제 이미지를 불러오지 못했습니다. 아래에서 원본 PDF를 열 수 있습니다.";
      }
      if (retryBtn) {
        retryBtn.hidden = false;
      }
      console.warn("Official PDF render failed:", err);
    }
  }

  for (const btn of formButtons) {
    btn.addEventListener("click", () => {
      const targetForm = btn.dataset.formBtn || "odd";
      renderForm(targetForm);
    });
  }

  if (retryBtn) {
    retryBtn.addEventListener("click", () => {
      renderForm(activeForm);
    });
  }

  // 클릭 없이 즉시 현재 형의 문제를 렌더링한다.
  renderForm(activeForm);
}
