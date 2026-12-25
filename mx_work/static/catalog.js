(() => {
  const tree = document.querySelector("#catalog-tree");
  const toolbar = document.querySelector("#catalog-edit-toolbar");
  if (!tree || !toolbar) return;

  const preview = document.createElement("div");
  preview.className = "catalog-thumbnail-preview";
  preview.hidden = true;
  const previewImage = document.createElement("img");
  previewImage.alt = "";
  preview.appendChild(previewImage);
  document.body.appendChild(preview);
  const thumbnailToggle = document.querySelector("#catalog-show-thumbnails");
  let thumbnailsEnabled = thumbnailToggle ? thumbnailToggle.checked : false;

  const positionPreview = (x, y) => {
    const padding = 14;
    const width = preview.offsetWidth;
    const height = preview.offsetHeight;
    let left = x + padding;
    let top = y + padding;
    if (left + width > window.innerWidth - padding) left = x - width - padding;
    if (top + height > window.innerHeight - padding) top = window.innerHeight - height - padding;
    preview.style.left = `${Math.max(padding, left)}px`;
    preview.style.top = `${Math.max(padding, top)}px`;
  };

  const showPreview = (link, x, y) => {
    if (!thumbnailsEnabled) return;
    preview.hidden = false;
    if (previewImage.getAttribute("src") !== link.dataset.thumbnailUrl) {
      previewImage.removeAttribute("src");
      previewImage.src = link.dataset.thumbnailUrl;
    }
    positionPreview(x, y);
  };

  if (thumbnailToggle) {
    thumbnailToggle.addEventListener("change", () => {
      thumbnailsEnabled = thumbnailToggle.checked;
      if (!thumbnailsEnabled) {
        preview.hidden = true;
        previewImage.removeAttribute("src");
      }
    });
  }

  tree.addEventListener("pointerover", (event) => {
    const link = event.target.closest("a[data-thumbnail-url]");
    if (!link || event.pointerType === "touch") return;
    showPreview(link, event.clientX, event.clientY);
  });
  tree.addEventListener("pointermove", (event) => {
    if (preview.hidden) return;
    positionPreview(event.clientX, event.clientY);
  });
  tree.addEventListener("pointerout", (event) => {
    const link = event.target.closest("a[data-thumbnail-url]");
    if (!link || link.contains(event.relatedTarget)) return;
    preview.hidden = true;
  });
  tree.addEventListener("focusin", (event) => {
    const link = event.target.closest("a[data-thumbnail-url]");
    if (!link) return;
    const bounds = link.getBoundingClientRect();
    showPreview(link, bounds.right, bounds.top);
  });
  tree.addEventListener("focusout", (event) => {
    if (event.target.matches("a[data-thumbnail-url]")) preview.hidden = true;
  });
  previewImage.addEventListener("error", () => {
    preview.hidden = true;
  });
  window.addEventListener("scroll", () => {
    preview.hidden = true;
  }, true);

  const moveTarget = document.querySelector("#catalog-move-target");
  const collapseAllButton = document.querySelector("#catalog-collapse-all");
  const moveSelectedButton = document.querySelector("#catalog-move-selected");
  const newTopicInput = document.querySelector("#catalog-new-topic");
  const createTopicButton = document.querySelector("#catalog-create-topic");
  const selectedCount = document.querySelector("#catalog-selected-count");
  const saveButton = document.querySelector("#catalog-edit-save");
  const cancelButton = document.querySelector("#catalog-edit-cancel");
  const status = document.querySelector("#catalog-edit-status");
  const csrfToken = document.querySelector('meta[name="csrf-token"]').content;

  let editing = false;
  let dirty = false;
  let draggedRows = [];

  const topicElements = () => [...tree.querySelectorAll(":scope > .catalog-topic")];
  const rowElements = () => [...tree.querySelectorAll(".catalog-worksheet")];
  const selectedRows = () =>
    rowElements().filter((row) => row.querySelector(".catalog-worksheet-select").checked);

  const escapeText = (value) =>
    String(value).replace(/[&<>"']/g, (character) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      "\"": "&quot;",
      "'": "&#039;",
    })[character]);

  const setStatus = (message, isError = false) => {
    status.textContent = message;
    status.classList.toggle("catalog-edit-error", isError);
  };

  const setDirty = () => {
    dirty = true;
    saveButton.disabled = false;
    setStatus("Unsaved changes");
    renumber();
  };

  const renumber = () => {
    topicElements().forEach((topic, topicIndex) => {
      topic.querySelector(":scope > summary .catalog-sequence").textContent =
        String(topicIndex + 1);
      let topicCount = 0;
      [...topic.querySelectorAll(":scope > .catalog-topic-body > .catalog-subtopic")].forEach(
        (subtopic, subtopicIndex) => {
          const sequence = subtopic.querySelector(".catalog-subtopic-heading span");
          if (sequence) sequence.textContent = String(subtopicIndex + 1);
          const rows = [...subtopic.querySelectorAll(".catalog-worksheet")];
          rows.forEach((row, worksheetIndex) => {
            row.querySelector(".catalog-sequence").textContent =
              String(worksheetIndex + 1);
          });
          topicCount += rows.length;
        }
      );
      topic.querySelector(".catalog-topic-count").textContent =
        `${topicCount} file${topicCount === 1 ? "" : "s"}`;
      const deleteButton = topic.querySelector(".catalog-topic-delete");
      deleteButton.disabled = topicCount > 0;
      deleteButton.title = topicCount > 0
        ? "Move or delete all PDFs before deleting this topic"
        : "Delete topic";
    });
  };

  const refreshTargets = () => {
    const options = [];
    topicElements().forEach((topic, topicIndex) => {
      [...topic.querySelectorAll(".catalog-subtopic")].forEach(
        (subtopic, subtopicIndex) => {
          const topicName = topic.dataset.topicName;
          const subtopicName = subtopic.dataset.subtopicName;
          const label = subtopicName
            ? `${topicName} / ${subtopicName}`
            : topicName;
          options.push(
            `<option value="${topicIndex}:${subtopicIndex}">${escapeText(label)}</option>`
          );
        }
      );
    });
    moveTarget.innerHTML = options.join("");
  };

  const refreshSelection = () => {
    const count = selectedRows().length;
    selectedCount.textContent = `${count} selected`;
    moveSelectedButton.disabled = count === 0 || !moveTarget.value;
    createTopicButton.disabled = count === 0 || !newTopicInput.value.trim();
  };

  const destinationList = (value) => {
    const [topicIndex, subtopicIndex] = value.split(":").map(Number);
    const topic = topicElements()[topicIndex];
    const subtopics = topic ? [...topic.querySelectorAll(".catalog-subtopic")] : [];
    const subtopic = subtopics[subtopicIndex];
    return subtopic ? subtopic.querySelector(".catalog-worksheet-list") : null;
  };

  const appendRows = (rows, list) => {
    if (!list || !rows.length) return;
    rows.forEach((row) => list.appendChild(row));
    rows.forEach((row) => {
      row.querySelector(".catalog-worksheet-select").checked = false;
    });
    const details = list.closest(".catalog-topic");
    if (details) details.open = true;
    refreshSelection();
    setDirty();
  };

  const startEditing = () => {
    editing = true;
    toolbar.hidden = false;
    document.body.classList.add("catalog-editing");
    refreshTargets();
    refreshSelection();
    setStatus("");
  };

  const stopEditing = () => {
    editing = false;
    dirty = false;
    toolbar.hidden = true;
    document.body.classList.remove("catalog-editing");
    saveButton.disabled = true;
    setStatus("");
    rowElements().forEach((row) => {
      row.querySelector(".catalog-worksheet-select").checked = false;
    });
    refreshSelection();
  };

  const organization = () =>
    topicElements()
      .map((topic) => ({
        name: topic.dataset.topicName,
        subtopics: [...topic.querySelectorAll(".catalog-subtopic")]
          .map((subtopic) => ({
            name: subtopic.dataset.subtopicName || null,
            pdf_ids: [...subtopic.querySelectorAll(".catalog-worksheet")].map(
              (row) => Number(row.dataset.pdfId)
            ),
          }))
          .filter((subtopic) => subtopic.pdf_ids.length),
      }))
      .filter((topic) => topic.subtopics.length);

  const postSave = async () => {
    const response = await fetch(tree.dataset.saveUrl, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": csrfToken,
      },
      body: JSON.stringify({ topics: organization() }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "The catalog could not be saved.");
    return data;
  };

  const finishWorksheetRename = (row) => {
    row.querySelector(".catalog-worksheet-name").hidden = false;
    row.querySelector(".catalog-worksheet-name-input").hidden = true;
    row.querySelector(".catalog-worksheet-edit").hidden = false;
    row.querySelector(".catalog-worksheet-name-save").hidden = true;
    row.querySelector(".catalog-worksheet-name-cancel").hidden = true;
  };

  const finishTopicRename = (topic) => {
    topic.querySelector(".catalog-topic-name").hidden = false;
    topic.querySelector(".catalog-topic-name-input").hidden = true;
    topic.querySelector(".catalog-topic-edit").hidden = false;
    topic.querySelector(".catalog-topic-name-save").hidden = true;
    topic.querySelector(".catalog-topic-name-cancel").hidden = true;
  };

  tree.addEventListener("click", (event) => {
    const edit = event.target.closest(".catalog-topic-edit");
    const cancel = event.target.closest(".catalog-topic-name-cancel");
    const save = event.target.closest(".catalog-topic-name-save");
    if (!edit && !cancel && !save) return;
    event.preventDefault();
    event.stopPropagation();
    const topic = event.target.closest(".catalog-topic");
    const name = topic.querySelector(".catalog-topic-name");
    const input = topic.querySelector(".catalog-topic-name-input");
    if (edit) {
      input.value = topic.dataset.topicName;
      name.hidden = true;
      edit.hidden = true;
      input.hidden = false;
      topic.querySelector(".catalog-topic-name-save").hidden = false;
      topic.querySelector(".catalog-topic-name-cancel").hidden = false;
      input.focus();
      input.select();
      return;
    }
    if (cancel) {
      finishTopicRename(topic);
      return;
    }

    const topicName = input.value.trim();
    if (!topicName) {
      setStatus("Enter a topic name.", true);
      input.focus();
      return;
    }
    const duplicate = topicElements().some(
      (item) =>
        item !== topic &&
        item.dataset.topicName.toLocaleLowerCase() === topicName.toLocaleLowerCase()
    );
    if (duplicate) {
      setStatus("Topic names must be unique within the subject.", true);
      input.focus();
      return;
    }
    topic.dataset.topicName = topicName;
    name.textContent = topicName;
    topic.querySelector(".catalog-topic-edit")
      .setAttribute("aria-label", `Edit ${topicName}`);
    topic.querySelector(".catalog-topic-delete")
      .setAttribute("aria-label", `Delete ${topicName}`);
    finishTopicRename(topic);
    refreshTargets();
    setDirty();
  });

  tree.addEventListener("click", (event) => {
    const deleteButton = event.target.closest(".catalog-topic-delete");
    if (!deleteButton) return;
    event.preventDefault();
    event.stopPropagation();
    const topic = deleteButton.closest(".catalog-topic");
    if (topic.querySelector(".catalog-worksheet")) {
      setStatus("Move or delete all PDFs before deleting this topic.", true);
      return;
    }
    if (!window.confirm(`Delete the empty topic "${topic.dataset.topicName}"?`)) return;
    topic.remove();
    refreshTargets();
    setDirty();
    setStatus("Empty topic deleted from this draft.");
  });

  tree.addEventListener("keydown", (event) => {
    if (!event.target.matches(".catalog-topic-name-input")) return;
    event.stopPropagation();
    if (event.key === "Enter") {
      event.preventDefault();
      event.target.closest(".catalog-topic")
        .querySelector(".catalog-topic-name-save").click();
    }
    if (event.key === "Escape") {
      event.preventDefault();
      event.target.closest(".catalog-topic")
        .querySelector(".catalog-topic-name-cancel").click();
    }
  });

  tree.addEventListener("click", async (event) => {
    const deleteButton = event.target.closest(".catalog-worksheet-delete");
    if (!deleteButton) return;
    const row = deleteButton.closest(".catalog-worksheet");
    const worksheetName = row.querySelector(".catalog-worksheet-name").textContent.trim();
    if (dirty) {
      setStatus("Save or cancel organization changes before deleting a worksheet.", true);
      return;
    }
    if (!window.confirm(
      `Delete "${worksheetName}"?\n\nThis permanently removes the PDF and its thumbnail.`
    )) return;
    deleteButton.disabled = true;
    setStatus("Deleting worksheet…");
    try {
      const response = await fetch(row.dataset.deleteUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrfToken,
        },
        body: JSON.stringify({ confirmed: true }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "The worksheet could not be deleted.");
      const subtopic = row.closest(".catalog-subtopic");
      const topic = row.closest(".catalog-topic");
      row.remove();
      if (subtopic && !subtopic.querySelector(".catalog-worksheet")) {
        subtopic.remove();
      }
      if (topic && !topic.querySelector(".catalog-subtopic")) {
        topic.remove();
      }
      renumber();
      refreshTargets();
      refreshSelection();
      setStatus(data.message || "Worksheet deleted.");
    } catch (error) {
      setStatus(error.message, true);
      deleteButton.disabled = false;
    }
  });

  tree.addEventListener("click", async (event) => {
    const edit = event.target.closest(".catalog-worksheet-edit");
    const cancel = event.target.closest(".catalog-worksheet-name-cancel");
    const save = event.target.closest(".catalog-worksheet-name-save");
    if (!edit && !cancel && !save) return;
    const row = event.target.closest(".catalog-worksheet");
    const name = row.querySelector(".catalog-worksheet-name");
    const input = row.querySelector(".catalog-worksheet-name-input");
    if (edit) {
      input.value = name.textContent.trim();
      name.hidden = true;
      input.hidden = false;
      edit.hidden = true;
      row.querySelector(".catalog-worksheet-name-save").hidden = false;
      row.querySelector(".catalog-worksheet-name-cancel").hidden = false;
      input.focus();
      input.select();
      return;
    }
    if (cancel) {
      finishWorksheetRename(row);
      return;
    }

    const worksheetName = input.value.trim();
    if (!worksheetName) {
      setStatus("Enter a worksheet name.", true);
      input.focus();
      return;
    }
    save.disabled = true;
    setStatus("Saving worksheet name…");
    try {
      const response = await fetch(row.dataset.renameUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrfToken,
        },
        body: JSON.stringify({ worksheet: worksheetName }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "The worksheet name could not be saved.");
      name.textContent = data.worksheet;
      name.title = data.worksheet;
      row.querySelector(".catalog-worksheet-edit")
        .setAttribute("aria-label", `Edit ${data.worksheet}`);
      finishWorksheetRename(row);
      setStatus(data.message || "Worksheet name saved.");
    } catch (error) {
      setStatus(error.message, true);
    } finally {
      save.disabled = false;
    }
  });

  tree.addEventListener("keydown", (event) => {
    if (!event.target.matches(".catalog-worksheet-name-input")) return;
    if (event.key === "Enter") {
      event.preventDefault();
      event.target.closest(".catalog-worksheet").querySelector(".catalog-worksheet-name-save").click();
    }
    if (event.key === "Escape") {
      event.target.closest(".catalog-worksheet").querySelector(".catalog-worksheet-name-cancel").click();
    }
  });

  cancelButton.addEventListener("click", () => {
    if (dirty && !window.confirm("Discard all unsaved catalog changes?")) return;
    dirty = false;
    window.location.reload();
  });
  saveButton.addEventListener("click", async () => {
    saveButton.disabled = true;
    cancelButton.disabled = true;
    setStatus("Saving…");
    try {
      const result = await postSave();
      stopEditing();
      startEditing();
      setStatus(result.message || "Saved");
    } catch (error) {
      setStatus(error.message, true);
      saveButton.disabled = false;
      cancelButton.disabled = false;
    }
  });

  tree.addEventListener("change", (event) => {
    if (event.target.matches(".catalog-worksheet-select")) refreshSelection();
  });
  collapseAllButton.addEventListener("click", () => {
    topicElements().forEach((topic) => {
      topic.open = false;
    });
  });
  newTopicInput.addEventListener("input", refreshSelection);
  moveSelectedButton.addEventListener("click", () => {
    appendRows(selectedRows(), destinationList(moveTarget.value));
  });
  createTopicButton.addEventListener("click", () => {
    const topicName = newTopicInput.value.trim();
    if (!topicName || !selectedRows().length) return;
    const duplicate = topicElements().some(
      (topic) => topic.dataset.topicName.toLocaleLowerCase() === topicName.toLocaleLowerCase()
    );
    if (duplicate) {
      setStatus("That topic already exists. Choose it from Move selected.", true);
      return;
    }
    const topic = document.createElement("details");
    topic.className = "catalog-topic";
    topic.dataset.topicName = topicName;
    topic.open = true;
    topic.innerHTML = `
      <summary>
        <span class="catalog-sequence"></span>
        <span class="catalog-topic-name-cell">
          <strong class="catalog-topic-name">${escapeText(topicName)}</strong>
          <input class="catalog-topic-name-input" type="text" maxlength="120"
                 aria-label="Topic name" hidden>
          <button class="catalog-topic-edit catalog-edit-only" type="button"
                  title="Edit topic name" aria-label="Edit ${escapeText(topicName)}">✎</button>
          <button class="catalog-topic-delete catalog-edit-only" type="button"
                  title="Delete topic" aria-label="Delete ${escapeText(topicName)}">🗑</button>
          <button class="catalog-topic-name-save" type="button" hidden>Save</button>
          <button class="catalog-topic-name-cancel" type="button" hidden>Cancel</button>
        </span>
        <small class="catalog-topic-count"></small>
      </summary>
      <div class="catalog-topic-body">
        <section class="catalog-subtopic" data-subtopic-name="">
          <div class="catalog-worksheet-list"></div>
        </section>
      </div>`;
    tree.appendChild(topic);
    appendRows(selectedRows(), topic.querySelector(".catalog-worksheet-list"));
    newTopicInput.value = "";
    refreshTargets();
    refreshSelection();
  });

  tree.addEventListener("dragstart", (event) => {
    if (!editing || !event.target.matches(".catalog-row-handle")) return;
    const row = event.target.closest(".catalog-worksheet");
    const selected = selectedRows();
    draggedRows = selected.includes(row) ? selected : [row];
    draggedRows.forEach((item) => item.classList.add("catalog-dragging"));
    event.dataTransfer.effectAllowed = "move";
  });
  tree.addEventListener("dragover", (event) => {
    if (!editing || !draggedRows.length) return;
    const list = event.target.closest(".catalog-worksheet-list");
    if (!list) return;
    event.preventDefault();
    const members = new Set(draggedRows);
    const rows = [...list.querySelectorAll(".catalog-worksheet")];
    const after = rows.find(
      (row) =>
        !members.has(row) &&
        event.clientY <= row.getBoundingClientRect().top + row.offsetHeight / 2
    );
    const previous = rows.map((row) => row.dataset.pdfId);
    draggedRows.forEach((row) => {
      if (after) list.insertBefore(row, after);
      else list.appendChild(row);
    });
    const next = [...list.querySelectorAll(".catalog-worksheet")].map(
      (row) => row.dataset.pdfId
    );
    if (previous.join(",") !== next.join(",")) setDirty();
  });
  tree.addEventListener("dragend", () => {
    draggedRows.forEach((row) => row.classList.remove("catalog-dragging"));
    draggedRows = [];
    refreshTargets();
  });
  tree.addEventListener("click", (event) => {
    if (!editing || !event.target.closest(".catalog-worksheet-name, .catalog-open-link")) return;
    if (!dirty) return;
    event.preventDefault();
    window.alert("Save or cancel your catalog changes before opening a worksheet.");
  });

  window.addEventListener("beforeunload", (event) => {
    if (!editing || !dirty) return;
    event.preventDefault();
    event.returnValue = "";
  });
  document.addEventListener("click", (event) => {
    if (!editing || !dirty) return;
    const link = event.target.closest("a");
    if (!link || link.target === "_blank") return;
    if (!window.confirm("Leave this page and discard unsaved catalog changes?")) {
      event.preventDefault();
    }
  });

  startEditing();
})();
