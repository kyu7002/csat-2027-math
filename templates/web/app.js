function renderMath() {
  if (typeof window.renderMathInElement !== "function") {
    return;
  }
  window.renderMathInElement(document.body, {
    delimiters: [
      { left: "$$", right: "$$", display: true },
      { left: "$", right: "$", display: false },
      { left: "\\(", right: "\\)", display: false },
      { left: "\\[", right: "\\]", display: true },
    ],
    ignoredTags: ["script", "noscript", "style", "textarea", "pre", "code"],
    throwOnError: false,
    strict: false,
  });
  document.documentElement.dataset.katexRendered = "true";
}

async function copyPlainText(text) {
  if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // 비보안 컨텍스트 등에서 클립보드 권한 차단 시 아래 폴백 실행
    }
  }
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "");
  textarea.style.position = "fixed";
  textarea.style.opacity = "0";
  document.body.appendChild(textarea);
  textarea.select();
  let ok = false;
  try {
    ok = document.execCommand("copy");
  } catch {
    ok = false;
  }
  document.body.removeChild(textarea);
  return ok;
}

function flashButtonLabel(button, copiedText) {
  const original = button.dataset.origLabel || button.textContent;
  button.dataset.origLabel = original;
  button.textContent = copiedText;
  button.dataset.copied = "true";
  window.setTimeout(() => {
    button.textContent = original;
    delete button.dataset.copied;
  }, 1800);
}

function initCopyButtons() {
  document.addEventListener("click", async (event) => {
    const codeBtn = event.target.closest("[data-copy-code]");
    if (codeBtn) {
      const targetId = codeBtn.getAttribute("data-copy-code");
      const targetEl = targetId ? document.getElementById(targetId) : null;
      if (targetEl) {
        const plainCode = targetEl.textContent || "";
        await copyPlainText(plainCode);
        flashButtonLabel(codeBtn, "평문 복사됨");
      }
      return;
    }

    const cmdBtn = event.target.closest("[data-copy-command]");
    if (cmdBtn) {
      const cmd = cmdBtn.getAttribute("data-copy-command") || "";
      if (cmd) {
        await copyPlainText(cmd);
        flashButtonLabel(cmdBtn, "명령 복사됨");
      }
    }
  });
}

function initCodeTabs() {
  const tabGroups = document.querySelectorAll("[data-tab-group]");
  for (const group of tabGroups) {
    const buttons = Array.from(group.querySelectorAll("[data-code-tab]"));
    const panels = Array.from(group.querySelectorAll("[data-code-panel]"));
    for (const btn of buttons) {
      btn.addEventListener("click", () => {
        const key = btn.dataset.codeTab;
        for (const b of buttons) {
          const active = b.dataset.codeTab === key;
          b.classList.toggle("active", active);
          b.setAttribute("aria-selected", active ? "true" : "false");
        }
        for (const p of panels) {
          p.classList.toggle("active", p.dataset.codePanel === key);
        }
      });
    }
  }
}

function initExternalFormChoiceToggle(container) {
  const formButtons = Array.from(container.querySelectorAll("[data-form-btn]"));
  const choiceLists = Array.from(container.querySelectorAll("[data-choices-form]"));
  if (!formButtons.length || !choiceLists.length) return;

  for (const btn of formButtons) {
    btn.addEventListener("click", () => {
      const targetForm = btn.dataset.formBtn || "odd";
      for (const b of formButtons) {
        const isMatch = b.dataset.formBtn === targetForm;
        b.classList.toggle("active", isMatch);
        b.setAttribute("aria-pressed", isMatch ? "true" : "false");
      }
      for (const listEl of choiceLists) {
        listEl.hidden = listEl.dataset.choicesForm !== targetForm;
      }
    });
  }
}

async function initViewerIfPresent() {
  const viewerEl = document.querySelector(".pdf-viewer-card");
  if (!viewerEl) return;
  if (viewerEl.querySelector("script.viewer-config")) {
    const mod = await import("./pdf_viewer.js");
    if (typeof mod.initPdfViewer === "function") {
      mod.initPdfViewer(viewerEl);
    }
  } else {
    initExternalFormChoiceToggle(viewerEl);
  }
}

function bootstrap() {
  renderMath();
  initCopyButtons();
  initCodeTabs();
  initViewerIfPresent();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", bootstrap);
} else {
  bootstrap();
}
