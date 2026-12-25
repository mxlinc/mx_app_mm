(() => {
  const root = document.querySelector("#assignment-page");
  const studentId = root.dataset.studentId;
  const studentPicker = document.querySelector("#assignment-student");
  const csrfToken = document.querySelector('meta[name="csrf-token"]').content;
  const subject = document.querySelector("#assign-subject");
  const topic = document.querySelector("#assign-topic");
  const subtopic = document.querySelector("#assign-subtopic");
  const worksheet = document.querySelector("#assign-worksheet");
  const assignButton = document.querySelector("#assign-work");
  const status = document.querySelector("#assignment-status");
  const mathList = document.querySelector("#assignment-math-list");
  const englishList = document.querySelector("#assignment-english-list");
  const printButton = document.querySelector("#print-teacher-assignments");
  const archiveButton = document.querySelector("#archive-ready-assignments");
  const acceptProposedButton = document.querySelector("#accept-proposed-assignments");
  const reviewButton = document.querySelector("#review-assignments");
  const proposalReportButton = document.querySelector("#proposal-report");
  const reviewDialog = document.querySelector("#assignment-review-dialog");
  const closeReviewButton = document.querySelector("#close-assignment-review");
  const exportReviewButton = document.querySelector("#export-assignment-review");
  const reviewSummary = document.querySelector("#assignment-review-summary");
  const reviewList = document.querySelector("#assignment-review-list");
  const historyToggle = document.querySelector("#show-assignment-history");
  const appRoot = document.querySelector('meta[name="app-root"]').content.replace(/\/$/, "");
  const appUrl = (path) => `${appRoot}${path}`;

  studentPicker.addEventListener("change", () => {
    if (!studentPicker.value) return;
    window.location.assign(appUrl(`/students/${studentPicker.value}/assignments`));
  });
  if (!studentId) {
    studentPicker.disabled = true;
    mathList.innerHTML = '<div class="empty compact-empty">No active student selected.</div>';
    englishList.innerHTML = '<div class="empty compact-empty">No active student selected.</div>';
  }

  const requestJson = async (url, method = "GET", body = null) => {
    const response = await fetch(appUrl(url), {
      method,
      headers: body ? { "Content-Type": "application/json", "X-CSRF-Token": csrfToken } : {},
      body: body ? JSON.stringify(body) : null,
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "The request failed.");
    return data;
  };

  const sequenceText = (value) => String(value ?? "");
  let catalogTopics = [];

  const renderAssignment = (item) => {
    const row = document.createElement("div");
    row.className = "assignment-row";
    const sequence = document.createElement("span");
    sequence.className = "assignment-sequence";
    const topicNumber = document.createElement("strong");
    topicNumber.className = "topic-sequence";
    topicNumber.textContent = sequenceText(item.topic_sequence);
    const divider = document.createElement("span");
    divider.textContent = ".";
    const worksheetNumber = document.createElement("strong");
    worksheetNumber.className = "worksheet-sequence";
    worksheetNumber.textContent = sequenceText(item.worksheet_sequence);
    sequence.append(topicNumber, divider, worksheetNumber);
    const description = document.createElement("a");
    description.className = "assignment-description";
    description.href = item.pdf_url;
    description.target = "_blank";
    description.rel = "noopener";
    description.textContent = `${item.topic}${item.subtopic ? ` / ${item.subtopic}` : ""} · ${item.worksheet}`;
    description.title = description.textContent;
    if (item.notes) {
      const comment = document.createElement("small");
      comment.textContent = ` · ${item.notes}`;
      description.appendChild(comment);
    }
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "assignment-delete";
    remove.textContent = "✕";
    remove.title = "Delete assignment";
    remove.setAttribute("aria-label", `Delete ${item.worksheet}`);
    remove.addEventListener("click", async () => {
      remove.disabled = true;
      try {
        await requestJson(
          `/api/students/${studentId}/assignments/${item.id}/delete`,
          "POST",
          {}
        );
        await loadAssignments();
      } catch (error) {
        status.textContent = error.message;
        remove.disabled = false;
      }
    });
    const hold = document.createElement("button");
    hold.type = "button";
    hold.className = "assignment-hold";
    const onHold = item.status === "Hold";
    hold.textContent = onHold ? "▶" : "✋";
    hold.title = onHold ? "Remove hold" : "Put assignment on hold";
    hold.setAttribute(
      "aria-label",
      `${onHold ? "Remove hold from" : "Put"} ${item.worksheet}${onHold ? "" : " on hold"}`
    );
    const canToggleHold = ["Assigned", "Proposed", "Hold"].includes(item.status);
    hold.hidden = false;
    hold.disabled = !canToggleHold;
    if (!canToggleHold) {
      hold.textContent = "";
      hold.title = "Hold is unavailable for this status";
      hold.setAttribute("aria-label", "Hold unavailable");
    }
    hold.addEventListener("click", async () => {
      hold.disabled = true;
      try {
        await requestJson(
          `/api/students/${studentId}/assignments/${item.id}/hold`,
          "POST",
          { hold: !onHold }
        );
        await loadAssignments();
      } catch (error) {
        status.textContent = error.message;
        hold.disabled = false;
      }
    });
    const assignmentStatus = document.createElement("span");
    assignmentStatus.className = `assignment-status-badge assignment-status-${item.status.toLowerCase()}`;
    if (item.status === "History") {
      const archivedAt = item.archived_at ? new Date(item.archived_at) : null;
      assignmentStatus.textContent = archivedAt
        ? new Intl.DateTimeFormat("en-GB", {
            day: "numeric",
            month: "short",
          }).format(archivedAt)
        : "";
    } else {
      assignmentStatus.textContent = item.status;
    }
    row.append(sequence, description, assignmentStatus, hold, remove);
    return row;
  };

  const loadAssignments = async () => {
    mathList.innerHTML = '<div class="loading">Loading…</div>';
    englishList.innerHTML = '<div class="loading">Loading…</div>';
    try {
      const data = await requestJson(`/api/students/${studentId}/assignments`);
      const visible = data.assignments.filter(
        (item) => item.status !== "History" || historyToggle.checked
      );
      const math = visible.filter((item) => item.subject === "Math");
      const english = visible.filter((item) => item.subject !== "Math");
      mathList.replaceChildren(...math.map(renderAssignment));
      englishList.replaceChildren(...english.map(renderAssignment));
      if (!math.length) mathList.innerHTML = '<div class="empty compact-empty">No Math work.</div>';
      if (!english.length) englishList.innerHTML = '<div class="empty compact-empty">No English work.</div>';
    } catch (error) {
      mathList.textContent = error.message;
      englishList.replaceChildren();
    }
  };

  const loadTopics = async () => {
    topic.innerHTML = '<option value="">Loading…</option>';
    subtopic.innerHTML = '<option value="">Topic-level</option>';
    worksheet.innerHTML = '<option value="">Select worksheets…</option>';
    worksheet.disabled = true;
    assignButton.disabled = true;
    try {
      const data = await requestJson(`/api/assign/catalog/${subject.value}`);
      catalogTopics = data.topics;
      topic.replaceChildren(new Option("Select topic…", ""));
      catalogTopics.forEach((item, index) =>
        topic.add(new Option(`${sequenceText(item.sequence)} · ${item.name}`, String(index)))
      );
      topic.disabled = false;
    } catch (error) {
      topic.innerHTML = '<option value="">Unavailable</option>';
      status.textContent = error.message;
    }
  };

  const loadSubtopics = () => {
    worksheet.replaceChildren();
    worksheet.disabled = true;
    assignButton.disabled = true;
    const selectedTopic = catalogTopics[Number(topic.value)];
    if (!selectedTopic) {
      subtopic.replaceChildren(new Option("Topic-level", ""));
      return;
    }
    const hasNamedSubtopics = selectedTopic.subtopics.some((item) => item.name);
    const hasTopicLevel = selectedTopic.subtopics.some((item) => !item.name);
    subtopic.replaceChildren(
      new Option(hasNamedSubtopics && !hasTopicLevel ? "Select subtopic…" : "Topic-level", "")
    );
    selectedTopic.subtopics.forEach((item, index) => {
      if (item.name) {
        subtopic.add(new Option(`${sequenceText(item.sequence)} · ${item.name}`, String(index)));
      } else {
        subtopic.options[0].value = String(index);
      }
    });
    subtopic.disabled = !hasNamedSubtopics;
    loadWorksheets();
  };

  const loadWorksheets = () => {
    worksheet.replaceChildren();
    assignButton.disabled = true;
    const selectedTopic = catalogTopics[Number(topic.value)];
    if (!selectedTopic) return;
    let selectedSubtopic = selectedTopic.subtopics[Number(subtopic.value)];
    if (!subtopic.value || !selectedSubtopic) {
      const available = selectedTopic.subtopics.find((item) => !item.name);
      selectedSubtopic = available;
    }
    if (!selectedSubtopic) return;
    selectedSubtopic.worksheets.forEach((item) =>
      worksheet.add(new Option(
        `${sequenceText(item.sequence)} · ${item.name}`,
        String(item.pdf_id)
      ))
    );
    worksheet.disabled = false;
  };

  subject.addEventListener("change", loadTopics);
  historyToggle.addEventListener("change", () => {
    if (studentId) loadAssignments();
  });
  topic.addEventListener("change", loadSubtopics);
  subtopic.addEventListener("change", loadWorksheets);
  worksheet.addEventListener("change", () => {
    assignButton.disabled = worksheet.selectedOptions.length === 0;
  });
  assignButton.addEventListener("click", async () => {
    assignButton.disabled = true;
    status.textContent = "Assigning…";
    try {
      const selectedWorksheets = [...worksheet.selectedOptions].map(
        (option) => option.value
      );
      await requestJson(`/api/students/${studentId}/assignments/batch`, "POST", {
        pdf_ids: selectedWorksheets.map(Number),
      });
      [...worksheet.options].forEach((option) => {
        option.selected = false;
      });
      status.textContent = `${selectedWorksheets.length} worksheet${selectedWorksheets.length === 1 ? "" : "s"} assigned`;
      await loadAssignments();
    } catch (error) {
      status.textContent = error.message;
    } finally {
      assignButton.disabled = worksheet.selectedOptions.length === 0;
    }
  });
  printButton.addEventListener("click", async () => {
    printButton.disabled = true;
    printButton.textContent = "Preparing…";
    try {
      const response = await fetch(appUrl("/api/assignments/print"), {
        method: "POST",
        headers: { "X-CSRF-Token": csrfToken },
      });
      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.error || "Print files could not be generated.");
      }
      const blob = await response.blob();
      const disposition = response.headers.get("Content-Disposition") || "";
      const match = disposition.match(/filename\*?=(?:UTF-8''|")?([^";]+)/i);
      const filename = match ? decodeURIComponent(match[1]) : "print-files.zip";
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      link.click();
      URL.revokeObjectURL(url);
      if (studentId) await loadAssignments();
      const count = Number(response.headers.get("X-Assignment-Count") || 0);
      status.textContent = `${count} assignment${count === 1 ? "" : "s"} moved to Ready.`;
    } catch (error) {
      status.textContent = error.message;
    } finally {
      printButton.disabled = false;
      printButton.innerHTML = '<span class="button-icon" aria-hidden="true">🖨</span> Print';
    }
  });
  archiveButton.addEventListener("click", async () => {
    if (!window.confirm("Archive all Ready assignments for the selected teacher and create proposed next work?")) {
      return;
    }
    archiveButton.disabled = true;
    archiveButton.textContent = "Archiving…";
    try {
      const data = await requestJson("/api/assignments/archive", "POST", {});
      if (studentId) await loadAssignments();
      status.textContent = data.message;
    } catch (error) {
      status.textContent = error.message;
    } finally {
      archiveButton.disabled = false;
      archiveButton.innerHTML = '<span class="button-icon" aria-hidden="true">▣</span> Archive';
    }
  });
  acceptProposedButton.addEventListener("click", async () => {
    if (!window.confirm("Accept all Proposed assignments for the selected teacher?")) {
      return;
    }
    acceptProposedButton.disabled = true;
    acceptProposedButton.textContent = "Accepting…";
    try {
      const data = await requestJson("/api/assignments/accept-proposed", "POST", {});
      if (studentId) await loadAssignments();
      if (reviewDialog.open) await renderReview();
      status.textContent = data.message;
    } catch (error) {
      status.textContent = error.message;
    } finally {
      acceptProposedButton.disabled = false;
      acceptProposedButton.innerHTML = '<span class="button-icon" aria-hidden="true">✓</span> Accept Proposed';
    }
  });
  const renderReview = async () => {
    const statuses = [
      ...reviewDialog.querySelectorAll(".assignment-review-toolbar input:checked"),
    ].map((input) => input.value);
    if (!statuses.length) {
      reviewSummary.replaceChildren();
      reviewList.innerHTML = '<div class="empty">Select at least one status.</div>';
      return;
    }
    reviewList.innerHTML = '<div class="loading">Loading assignments…</div>';
    try {
      const query = new URLSearchParams(statuses.map((value) => ["status", value]));
      const data = await requestJson(`/api/assignments/review?${query}`);
      reviewSummary.replaceChildren();
      [
        ["Assignments", data.total],
        ["Students", data.student_count],
        ...Object.entries(data.counts),
      ].forEach(([label, value]) => {
        const card = document.createElement("div");
        const number = document.createElement("strong");
        number.textContent = value;
        const name = document.createElement("span");
        name.textContent = label;
        card.append(number, name);
        reviewSummary.appendChild(card);
      });
      if (!data.assignments.length) {
        reviewList.innerHTML = '<div class="empty">No assignments match these statuses.</div>';
        return;
      }
      const rows = data.assignments.map((item) => {
        const row = document.createElement("a");
        row.className = "assignment-review-row";
        row.href = item.pdf_url;
        row.target = "_blank";
        row.rel = "noopener";
        const student = document.createElement("strong");
        student.textContent = item.student_name;
        const subject = document.createElement("span");
        subject.textContent = item.subject;
        const worksheet = document.createElement("span");
        worksheet.textContent = [
          item.topic,
          item.subtopic,
          item.worksheet,
        ].filter(Boolean).join(" · ");
        worksheet.className = "assignment-review-worksheet";
        const sequence = document.createElement("span");
        sequence.textContent = [
          item.topic_sequence,
          item.worksheet_sequence,
        ].join(".");
        const badge = document.createElement("span");
        badge.className = `assignment-status-badge assignment-status-${item.status.toLowerCase()}`;
        badge.textContent = item.status;
        row.append(student, subject, sequence, worksheet, badge);
        return row;
      });
      reviewList.replaceChildren(...rows);
    } catch (error) {
      reviewList.textContent = error.message;
    }
  };
  reviewButton.addEventListener("click", () => {
    reviewDialog.showModal();
    renderReview();
  });
  proposalReportButton.addEventListener("click", () => {
    window.location.assign(appUrl("/api/assignments/proposal-report.xlsx"));
  });
  closeReviewButton.addEventListener("click", () => reviewDialog.close());
  exportReviewButton.addEventListener("click", () => {
    const statuses = [
      ...reviewDialog.querySelectorAll(".assignment-review-toolbar input:checked"),
    ].map((input) => input.value);
    if (!statuses.length) {
      window.alert("Select at least one assignment status to export.");
      return;
    }
    const query = new URLSearchParams(statuses.map((value) => ["status", value]));
    window.location.assign(appUrl(`/api/assignments/review.csv?${query}`));
  });
  reviewDialog.addEventListener("click", (event) => {
    if (event.target === reviewDialog) reviewDialog.close();
  });
  reviewDialog.querySelectorAll(".assignment-review-toolbar input").forEach((input) => {
    input.addEventListener("change", renderReview);
  });
  if (studentId) {
    loadTopics();
    loadAssignments();
  }
})();
