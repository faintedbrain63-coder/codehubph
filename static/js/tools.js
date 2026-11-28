(function () {
  "use strict";
  const directory = document.querySelector("[data-tools-directory]");
  if (directory) {
    let category = "all";
    const search = directory.querySelector("[data-tool-search]");
    const buttons = [...directory.querySelectorAll("[data-tool-category]")];
    const cards = [...directory.querySelectorAll("[data-tool-card]")];
    function filter() {
      const term = search.value.trim().toLocaleLowerCase();
      let count = 0;
      cards.forEach(card => {
        card.hidden = !(category === "all" || card.dataset.category === category) || !card.dataset.name.toLocaleLowerCase().includes(term);
        if (!card.hidden) count++;
      });
      directory.querySelector("[data-tool-count]").textContent = `${count} tool${count === 1 ? "" : "s"}`;
      directory.querySelector("[data-tool-empty]").hidden = count !== 0;
      buttons.forEach(button => { const active = button.dataset.toolCategory === category; button.classList.toggle("active", active); button.setAttribute("aria-pressed", String(active)); });
    }
    search.addEventListener("input", filter);
    buttons.forEach(button => button.addEventListener("click", () => { category = button.dataset.toolCategory; filter(); }));
    directory.querySelector("[data-clear-search]").addEventListener("click", () => { search.value = ""; category = "all"; filter(); search.focus(); });
  }
  const workspace = document.querySelector("[data-tool]");
  if (!workspace) return;
  const slug = workspace.dataset.tool;
  const query = selector => workspace.querySelector(selector);
  const all = selector => [...workspace.querySelectorAll(selector)];
  const engine = window.Toolbox;
  const status = query("[data-tool-status]");
  const objectURLs = new Set();
  function newURL(blob) { const url = URL.createObjectURL(blob); objectURLs.add(url); return url; }
  function releaseURL(url) { if (url) { URL.revokeObjectURL(url); objectURLs.delete(url); } }
  window.addEventListener("pagehide", () => objectURLs.forEach(url => URL.revokeObjectURL(url)));
  function notice(message = "", error = false) { status.textContent = message; status.className = `tool-status${message ? error ? " is-error" : " is-success" : ""}`; }
  function attempt(callback) { try { callback(); } catch (error) { notice(error.message || "Something went wrong. Please try again.", true); } }
  function download(blob, filename) {
    const url = newURL(blob);
    const link = document.createElement("a");
    link.href = url; link.download = filename; document.body.append(link); link.click(); link.remove();
    setTimeout(() => releaseURL(url), 60000);
  }
  all("[data-copy-output]").forEach(button => button.addEventListener("click", async () => {
    const output = query(button.dataset.copyOutput);
    if (!output.value) { notice("There is no text to copy yet.", true); return; }
    try {
      if (!navigator.clipboard?.writeText) throw new Error("Clipboard unavailable");
      await navigator.clipboard.writeText(output.value); notice("Copied to clipboard.");
    } catch (_) { output.focus(); output.select(); notice("Select the highlighted text and copy it manually.", true); }
  }));

  const form = query("[data-document-form]");
  if (form) {
    const input = form.querySelector('input[type="file"]');
    const list = query("[data-file-list]");
    const zone = query("[data-dropzone]");
    const result = query("[data-download-result]");
    const button = form.querySelector('[type="submit"]');
    let files = [], busy = false, resultURL, previewURL;
    const multiple = input.multiple;
    function resetResult() { result.hidden = true; releaseURL(resultURL); resultURL = null; }
    function showFiles() {
      input.required = files.length === 0;
      list.replaceChildren();
      files.forEach((file, index) => {
        const item = document.createElement("li"), label = document.createElement("span");
        label.textContent = `${index + 1}. ${file.name} (${(file.size / 1024 / 1024).toFixed(2)} MB)`;
        item.append(label);
        function action(text, description, callback, disabled) {
          const control = document.createElement("button"); control.type = "button"; control.textContent = text; control.setAttribute("aria-label", `${description} ${file.name}`); control.disabled = busy || disabled; control.addEventListener("click", callback); item.append(control);
        }
        if (multiple) {
          action("↑", "Move up", () => { [files[index - 1], files[index]] = [files[index], files[index - 1]]; resetResult(); showFiles(); }, index === 0);
          action("↓", "Move down", () => { [files[index + 1], files[index]] = [files[index], files[index + 1]]; resetResult(); showFiles(); }, index === files.length - 1);
        }
        action("×", "Remove", () => { files.splice(index, 1); input.value = ""; resetResult(); showFiles(); updatePreview(); }, false);
        list.append(item);
      });
    }
    function updatePreview() {
      const preview = query("[data-original-preview]");
      if (!preview) return;
      releaseURL(previewURL); previewURL = null;
      preview.hidden = !files.length;
      if (files.length) { previewURL = newURL(files[0]); query("[data-original-frame]").src = previewURL; }
      else query("[data-original-frame]").removeAttribute("src");
    }
    function selectFiles(selected) {
      if (busy) return;
      notice(); resetResult();
      const chosen = [...selected];
      files = []; showFiles(); updatePreview();
      if (!multiple && chosen.length > 1) { notice("Choose one PDF for this tool.", true); input.value = ""; return; }
      if (chosen.length > 10 || chosen.reduce((sum, file) => sum + file.size, 0) > 20 * 1024 * 1024) { notice("Choose up to 10 files totaling 20 MB or less.", true); input.value = ""; return; }
      const allowed = slug === "images-to-pdf" ? /\.(jpe?g|png|webp)$/i : /\.pdf$/i;
      if (chosen.some(file => !allowed.test(file.name))) { notice(slug === "images-to-pdf" ? "Choose JPG, PNG or WebP images." : "Choose PDF files only.", true); input.value = ""; return; }
      files = chosen; showFiles(); updatePreview();
    }
    input.addEventListener("change", () => selectFiles(input.files));
    form.addEventListener("input", event => { if (event.target !== input) { resetResult(); notice(); } });
    ["dragenter", "dragover"].forEach(event => zone.addEventListener(event, e => { e.preventDefault(); if (!busy) zone.classList.add("is-dragging"); }));
    ["dragleave", "drop"].forEach(event => zone.addEventListener(event, e => { e.preventDefault(); zone.classList.remove("is-dragging"); }));
    zone.addEventListener("drop", event => selectFiles(event.dataTransfer.files));
    form.addEventListener("submit", async event => {
      event.preventDefault();
      if (busy) return;
      notice(); resetResult();
      if (!files.length) { notice("Choose a file to get started.", true); input.focus(); return; }
      if (slug === "merge-pdf" && files.length < 2) { notice("Choose at least two PDFs to merge.", true); return; }
      if (!form.reportValidity()) return;
      busy = true; button.disabled = true; input.disabled = true; button.setAttribute("aria-busy", "true"); button.textContent = "Processing…"; showFiles();
      const options = [...form.querySelectorAll('.tool-document-options input, .tool-document-options select, .tool-document-options textarea')];
      try {
        const body = new FormData(form); body.delete("files"); files.forEach(file => body.append("files", file));
        options.forEach(field => { field.disabled = true; });
        const response = await fetch(form.action || location.href, { method: "POST", body, headers: { "X-Requested-With": "XMLHttpRequest" }, credentials: "same-origin" });
        if (!response.ok) {
          const isJSON = (response.headers.get("Content-Type") || "").includes("application/json");
          if (!isJSON) throw new Error(response.status === 403 ? "Your session expired. Refresh the page and try again." : "The file could not be processed. Please try a smaller file.");
          const data = await response.json();
          throw new Error(data.error || Object.values(data.errors || {}).flat().map(item => item.message).join(" ") || "Please check your files and settings.");
        }
        const blob = await response.blob();
        let filename = slug === "pdf-to-word" ? "document.docx" : slug === "pdf-to-text" ? "document.txt" : "document.pdf";
        const disposition = response.headers.get("Content-Disposition") || "";
        const encoded = /filename\*=UTF-8''([^;]+)/i.exec(disposition), plain = /filename="([^"]+)"/i.exec(disposition);
        if (encoded) { try { filename = decodeURIComponent(encoded[1]); } catch (_) {} }
        else if (plain) filename = plain[1];
        resultURL = newURL(blob); const link = query("[data-download-link]"); link.href = resultURL; link.download = filename;
        query("[data-download-name]").textContent = filename; result.hidden = false;
        notice("Processing complete. Download your file below.");
      } catch (error) { notice(error.message || "Could not connect. Please try again.", true); }
      finally { busy = false; button.disabled = false; input.disabled = false; options.forEach(field => { field.disabled = false; }); button.removeAttribute("aria-busy"); button.textContent = button.dataset.runLabel; showFiles(); }
    });
    return;
  }

  if (slug === "calculator") {
    const input = query("[data-calc-input]"), output = query("[data-calc-result]");
    function run() { attempt(() => { output.textContent = String(engine.calculate(input.value)); notice(); }); }
    input.addEventListener("keydown", event => { if (event.key === "Enter" || event.key === "=") { event.preventDefault(); run(); } if (event.key === "Escape") { input.value = ""; output.textContent = "0"; notice(); } });
    input.addEventListener("input", () => { output.textContent = "—"; notice(); });
    all("[data-calc-key]").forEach(button => button.addEventListener("click", () => {
      const key = button.dataset.calcKey;
      if (key === "=") { run(); return; }
      if (key === "clear") { input.value = ""; output.textContent = "0"; notice(); input.focus(); return; }
      const start = input.selectionStart ?? input.value.length, end = input.selectionEnd ?? start;
      if (key === "back") input.setRangeText("", start === end ? Math.max(0, start - 1) : start, end, "end");
      else if (input.value.length < 300) input.setRangeText(key, start, end, "end");
      output.textContent = "—"; notice(); input.focus();
    }));
  }

  if (slug === "unit-converter") {
    const category = query("[data-unit-category]"), from = query("[data-unit-from]"), to = query("[data-unit-to]"), value = query("[data-unit-value]"), output = query("[data-unit-result]");
    function options(select, names) { select.replaceChildren(...names.map(name => { const option = document.createElement("option"); option.value = option.textContent = name; return option; })); }
    function update() { output.textContent = "—"; notice(); if (value.value === "") return; attempt(() => { output.textContent = String(engine.convertUnit(value.valueAsNumber, category.value, from.value, to.value)); }); }
    function populate() { const names = Object.keys(engine.units[category.value]); options(from, names); options(to, names); to.selectedIndex = 1; update(); }
    options(category, Object.keys(engine.units)); populate();
    category.addEventListener("change", populate); [from, to, value].forEach(input => input.addEventListener("input", update));
    query("[data-unit-swap]").addEventListener("click", () => { [from.value, to.value] = [to.value, from.value]; update(); });
  }

  if (slug === "password-generator") {
    function generate() { query("[data-password-result]").value = ""; notice(); attempt(() => { query("[data-password-result]").value = engine.generatePassword(Number(query("[data-password-length]").value), all("[data-password-group]:checked").map(input => input.dataset.passwordGroup)); notice("A new password is ready."); }); }
    query("[data-password-generate]").addEventListener("click", generate);
    query("[data-password-length]").addEventListener("input", () => { query("[data-password-result]").value = ""; notice("Generate a password with your new settings."); });
    all("[data-password-group]").forEach(input => input.addEventListener("change", () => { query("[data-password-result]").value = ""; notice("Generate a password with your new settings."); })); generate();
  }

  const textInput = query("[data-text-input]"), textOutput = query("[data-text-output]");
  if (textInput) {
    function updateCounts() { const counts = engine.countText(textInput.value); all("[data-word-count]").forEach(item => { item.textContent = counts[item.dataset.wordCount].toLocaleString(); }); query("[data-reading-time]").textContent = `Estimated reading time: ${counts.minutes} min`; }
    if (slug === "word-counter") { textInput.addEventListener("input", updateCounts); updateCounts(); }
    else {
      textInput.addEventListener("input", () => { textOutput.value = ""; notice(); });
      all("[data-transform]").forEach(button => button.addEventListener("click", () => { textOutput.value = ""; notice(); attempt(() => { if (textInput.value.length > 2_000_000) throw new Error("Use up to 2 million characters at a time."); textOutput.value = engine.transformText(slug, button.dataset.transform, textInput.value); notice(slug === "json-formatter" ? "Valid JSON. Your result is ready." : "Your result is ready."); }); }));
      query("[data-download-text]").addEventListener("click", () => { if (!textOutput.value) { notice("Create a result before downloading.", true); return; } download(new Blob([textOutput.value], { type: slug === "json-formatter" ? "application/json;charset=utf-8" : "text/plain;charset=utf-8" }), slug === "json-formatter" ? "formatted.json" : "result.txt"); });
    }
    query("[data-text-clear]").addEventListener("click", () => { textInput.value = ""; if (textOutput) textOutput.value = ""; if (slug === "word-counter") updateCounts(); notice(); textInput.focus(); });
  }

  if (slug === "image-converter") {
    const input = query("[data-image-file]"), image = query("[data-image-element]"), width = query("[data-image-width]"), height = query("[data-image-height]"), ratio = query("[data-image-ratio]"), button = query("[data-image-convert]");
    let imageURL, resultURL, sourceWidth = 0, sourceHeight = 0, revision = 0;
    function invalidate() { revision++; query("[data-image-download]").hidden = true; releaseURL(resultURL); resultURL = null; notice(); }
    input.addEventListener("change", () => {
      invalidate(); releaseURL(imageURL); sourceWidth = sourceHeight = 0; width.value = height.value = ""; query("[data-image-preview]").hidden = true;
      const file = input.files[0]; if (!file) return;
      if (file.size > 20 * 1024 * 1024 || !["image/jpeg", "image/png", "image/webp"].includes(file.type)) { notice("Choose a JPG, PNG or WebP up to 20 MB.", true); return; }
      image.onload = () => {
        if (image.naturalWidth * image.naturalHeight > 20_000_000) { notice("This image exceeds 20 million pixels. Choose a smaller image.", true); image.removeAttribute("src"); return; }
        sourceWidth = image.naturalWidth; sourceHeight = image.naturalHeight;
        const scale = Math.min(1, 8192 / Math.max(sourceWidth, sourceHeight)); width.value = Math.max(1, Math.round(sourceWidth * scale)); height.value = Math.max(1, Math.round(sourceHeight * scale));
        query("[data-image-info]").textContent = `${file.name} · ${sourceWidth} × ${sourceHeight} pixels`; query("[data-image-preview]").hidden = false;
      };
      image.onerror = () => notice("This image could not be opened. Try another file.", true);
      imageURL = newURL(file); image.src = imageURL;
    });
    width.addEventListener("input", () => { invalidate(); if (ratio.checked && sourceWidth) height.value = Math.max(1, Math.round(Number(width.value) * sourceHeight / sourceWidth)); });
    height.addEventListener("input", () => { invalidate(); if (ratio.checked && sourceHeight) width.value = Math.max(1, Math.round(Number(height.value) * sourceWidth / sourceHeight)); });
    [ratio, query("[data-image-format]"), query("[data-image-quality]")].forEach(input => input.addEventListener("input", invalidate));
    button.addEventListener("click", async () => {
      invalidate(); const current = revision;
      try {
        if (!sourceWidth) throw new Error("Choose an image first.");
        const w = Number(width.value), h = Number(height.value), quality = Number(query("[data-image-quality]").value);
        if (![w, h].every(number => Number.isInteger(number) && number >= 1 && number <= 8192) || w * h > 20_000_000) throw new Error("Use dimensions from 1 to 8192 pixels, with no more than 20 million pixels in total.");
        if (!Number.isFinite(quality) || quality < 10 || quality > 100) throw new Error("Choose a quality between 10 and 100.");
        button.disabled = true;
        const canvas = document.createElement("canvas"); canvas.width = w; canvas.height = h;
        const context = canvas.getContext("2d"); if (!context) throw new Error("Image processing is unavailable in this browser.");
        const mime = query("[data-image-format]").value;
        if (mime === "image/jpeg") { context.fillStyle = "white"; context.fillRect(0, 0, w, h); }
        context.drawImage(image, 0, 0, w, h);
        const blob = await new Promise(resolve => canvas.toBlob(resolve, mime, quality / 100));
        canvas.width = canvas.height = 0;
        if (current !== revision) return;
        if (!blob || blob.type !== mime) throw new Error("Your browser cannot export that format. Choose JPG or PNG.");
        const extension = { "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp" }[mime];
        const filename = `converted-${w}x${h}.${extension}`; resultURL = newURL(blob);
        const link = query("[data-image-download-link]"); link.href = resultURL; link.download = filename; query("[data-image-download]").hidden = false;
        notice(`Your ${w} × ${h} ${extension.toUpperCase()} is ready.`);
      } catch (error) { notice(error.message, true); }
      finally { button.disabled = false; }
    });
  }
})();
