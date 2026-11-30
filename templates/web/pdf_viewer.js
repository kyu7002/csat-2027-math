const pdfCache = (window.__kicePdfCache = window.__kicePdfCache || {});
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

async function getPdfDocument(pdfjsLib, pdfUrl, basePath) {
  if (!pdfCache[pdfUrl]) {
    const cMapUrl = resolveAssetUrl(basePath, "vendor/pdfjs/cmaps/");
    const standardFontDataUrl = resolveAssetUrl(basePath, "vendor/pdfjs/standard_fonts/");
    const loadingTask = pdfjsLib.getDocument({
      url: pdfUrl,
      disableRange: true,
      disableAutoFetch: false,
      disableStream: false,
      cMapUrl,
      cMapPacked: true,
      standardFontDataUrl,
    });
    pdfCache[pdfUrl] = loadingTask.promise.catch((err) => {
      delete pdfCache[pdfUrl];
      throw err;
    });
  }
  return pdfCache[pdfUrl];
}

export function initPdfViewer(container) {
  const dataScript = container.querySelector("script.viewer-config");
  if (!dataScript) return;

  let config;
  try {
    config = JSON.parse(dataScript.textContent || "{}");
  } catch {
    return;
  }

  if (config.mode !== "kice_pdfjs_cors" || !config.pdf_url) {
    return;
  }

  const basePath = document.body.dataset.basePath || ".";
  const viewBtn = container.querySelector(".btn-view-problem");
  const formButtons = Array.from(container.querySelectorAll("[data-form-btn]"));
  const canvasWrap = container.querySelector(".viewer-canvas-wrap");
  const canvas = container.querySelector(".viewer-canvas");
  const statusEl = container.querySelector(".viewer-status");
  const directPageLink = container.querySelector(".viewer-direct-page-link");

  let activeForm = "odd";
  let currentRenderToken = 0;
  let activeRenderTask = null;

  function updateFormButtons(selectedForm) {
    for (const btn of formButtons) {
      const isMatch = btn.dataset.formBtn === selectedForm;
      btn.classList.toggle("active", isMatch);
      btn.setAttribute("aria-pressed", isMatch ? "true" : "false");
    }
    const meta = (config.forms || {})[selectedForm];
    if (directPageLink && meta && meta.page) {
      directPageLink.href = `${config.pdf_url}#page=${meta.page}`;
      const formLabel = selectedForm === "even" ? "짝수형" : "홀수형";
      directPageLink.textContent = `원본 PDF ${formLabel} ${meta.page}쪽 열기 ↗`;
    }
  }

  async function renderForm(formName) {
    const formMeta = (config.forms || {})[formName];
    if (!formMeta || !Array.isArray(formMeta.bbox_pt) || formMeta.bbox_pt.length !== 4) {
      if (statusEl) {
        statusEl.hidden = false;
        statusEl.textContent = "문항 좌표 정보가 없어 원본 PDF 링크를 이용해 주세요.";
      }
      return;
    }

    activeForm = formName;
    updateFormButtons(formName);
    const token = ++currentRenderToken;
    if (activeRenderTask) {
      try {
        activeRenderTask.cancel();
      } catch {
        // 이미 완료되었거나 취소된 렌더 작업 예외 무시
      }
      activeRenderTask = null;
    }

    if (canvasWrap) {
      canvasWrap.hidden = false;
    }
    if (statusEl) {
      statusEl.hidden = false;
      statusEl.textContent = "평가원 공식 PDF에서 문항 영역을 불러오는 중입니다…";
    }

    try {
      const pdfjsLib = await getPdfjsLib(basePath);
      const pdfDoc = await getPdfDocument(pdfjsLib, config.pdf_url, basePath);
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

      const availWidth = Math.max(260, (canvasWrap ? canvasWrap.clientWidth : 480) - 16);
      const cssScale = Math.min(2.4, Math.max(1.0, availWidth / cropWidthPt));
      const dpr = Math.min(window.devicePixelRatio || 1, 2.5);
      const renderScale = cssScale * dpr;

      const viewport = page.getViewport({
        scale: renderScale,
        offsetX: -cx0 * renderScale,
        offsetY: -cy0 * renderScale,
      });

      canvas.width = Math.ceil(cropWidthPt * renderScale);
      canvas.height = Math.ceil(cropHeightPt * renderScale);
      canvas.style.width = `${Math.round(cropWidthPt * cssScale)}px`;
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
      if (canvasWrap) {
        canvasWrap.classList.add("is-loaded");
      }
      if (statusEl) {
        statusEl.hidden = true;
      }
      if (viewBtn) {
        viewBtn.textContent = "문제 새로고침";
        viewBtn.setAttribute("aria-expanded", "true");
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
      canvas.hidden = true;
      if (statusEl) {
        statusEl.hidden = false;
        statusEl.textContent =
          "원격 평가원 PDF를 불러오지 못했습니다. 아래 '원본 PDF 열기' 또는 '평가원 기출 자료실' 링크를 이용해 주세요.";
      }
      console.warn("KICE PDF render failed:", err);
    }
  }

  updateFormButtons(activeForm);

  if (viewBtn) {
    viewBtn.addEventListener("click", () => {
      renderForm(activeForm);
    });
  }

  for (const btn of formButtons) {
    btn.addEventListener("click", () => {
      const targetForm = btn.dataset.formBtn || "odd";
      renderForm(targetForm);
    });
  }
}
