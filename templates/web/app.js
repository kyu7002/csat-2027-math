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
  if (typeof ResizeObserver === "function") {
    const fitViewer = () => {
      const offset = Number.parseFloat(getComputedStyle(viewerEl).scrollMarginBlockStart);
      viewerEl.classList.toggle("fits-viewport", viewerEl.offsetHeight + offset + 12 <= window.innerHeight);
    };
    new ResizeObserver(fitViewer).observe(viewerEl);
    window.addEventListener("resize", fitViewer);
  }
  if (viewerEl.querySelector("script.viewer-config")) {
    const mod = await import("./pdf_viewer.js");
    if (typeof mod.initPdfViewer === "function") {
      mod.initPdfViewer(viewerEl);
    }
  } else {
    initExternalFormChoiceToggle(viewerEl);
  }
}

function openDetailsForElement(targetEl) {
  if (!targetEl) return;
  if (targetEl.tagName === "DETAILS") {
    targetEl.open = true;
  }
  let ancestor = targetEl.parentElement ? targetEl.parentElement.closest("details") : null;
  while (ancestor) {
    ancestor.open = true;
    ancestor = ancestor.parentElement ? ancestor.parentElement.closest("details") : null;
  }
}

function highlightAltClaimRow(altId) {
  const prev = document.querySelectorAll("tr.is-highlighted-row");
  for (const row of prev) {
    row.classList.remove("is-highlighted-row");
  }
  if (!altId) return;
  const rows = document.querySelectorAll("tr[data-alt-claim-row]");
  const targetRow = Array.from(rows).find((row) => row.dataset.altClaimRow === altId);
  if (!targetRow) return;
  targetRow.classList.add("is-highlighted-row");
  window.requestAnimationFrame(() => {
    targetRow.scrollIntoView({ block: "center" });
  });
}

function initOutlineAndAnchorReveal() {
  const outline = document.querySelector(".item-outline");
  if (!outline) return;
  const links = Array.from(outline.querySelectorAll('a[href^="#"]'));
  const entries = links
    .map((link) => {
      const id = (link.getAttribute("href") || "").slice(1);
      const target = id ? document.getElementById(id) : null;
      return target ? { id, link, target } : null;
    })
    .filter(Boolean);

  let activeId = "";
  let rafId = 0;

  function setActive(id) {
    if (!id || id === activeId) return;
    activeId = id;
    for (const entry of entries) {
      const isMatch = entry.id === id;
      entry.link.classList.toggle("is-current", isMatch);
      if (isMatch) {
        entry.link.setAttribute("aria-current", "location");
      } else {
        entry.link.removeAttribute("aria-current");
      }
    }
  }

  function updateOutlineState() {
    rafId = 0;
    if (!entries.length) return;

    const outlineRect = outline.getBoundingClientRect();
    outline.classList.toggle("is-stuck", outlineRect.top <= 1 && window.scrollY > 40);

    const readingLine = outlineRect.bottom + 24;
    const isWide = window.innerWidth >= 960;
    const nearBottom = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 24;

    if (nearBottom) {
      const lastEntry = entries[entries.length - 1];
      if (lastEntry && lastEntry.target.getBoundingClientRect().top < window.innerHeight) {
        setActive(lastEntry.id);
        return;
      }
    }

    let current = entries[0].id;
    for (const entry of entries) {
      // 데스크톱 2열에서는 sticky 문제 영역이 아래 섹션의 활성 표시를 가리지 않도록 본문 흐름 기준으로 판정
      const measureEl =
        isWide && entry.id === "problem"
          ? entry.target.closest(".viewer-column") || entry.target
          : entry.target;
      if (measureEl.getBoundingClientRect().top <= readingLine) {
        current = entry.id;
      }
    }
    if (isWide && current === "problem" && window.scrollY < 40) {
      const sol = entries.find((e) => e.id === "solution");
      if (sol) current = sol.id;
    }
    setActive(current);
  }

  function scheduleUpdate() {
    if (!rafId) {
      rafId = window.requestAnimationFrame(updateOutlineState);
    }
  }

  if (entries.length) {
    window.addEventListener("scroll", scheduleUpdate, { passive: true });
    window.addEventListener("resize", scheduleUpdate, { passive: true });
    updateOutlineState();
  }

  document.addEventListener("click", (event) => {
    const modified = event.ctrlKey || event.metaKey || event.shiftKey || event.altKey;
    if (event.defaultPrevented || event.button !== 0 || modified) return;
    const anchor = event.target.closest('a[href^="#"]');
    if (!anchor) return;
    const targetId = (anchor.getAttribute("href") || "").slice(1);
    if (!targetId) return;
    const targetEl = document.getElementById(targetId);
    if (!targetEl) return;

    openDetailsForElement(targetEl);
    if (entries.some((e) => e.id === targetId)) {
      setActive(targetId);
    }

    const altClaimId = anchor.getAttribute("data-target-alt-claim");
    if (altClaimId) {
      highlightAltClaimRow(altClaimId);
    }
  });

  function revealFromHash() {
    let hashId = window.location.hash.slice(1);
    if (!hashId) return;
    try {
      hashId = decodeURIComponent(hashId);
    } catch {
      // Keep the literal segment if the URL contains an invalid percent escape.
    }
    const targetEl = document.getElementById(hashId);
    if (!targetEl) return;
    openDetailsForElement(targetEl);
    if (entries.some((e) => e.id === hashId)) {
      setActive(hashId);
    }
  }

  window.addEventListener("hashchange", revealFromHash);
  revealFromHash();
}

function bootstrap() {
  renderMath();
  initCopyButtons();
  initCodeTabs();
  initViewerIfPresent();
  initOutlineAndAnchorReveal();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", bootstrap);
} else {
  bootstrap();
}
