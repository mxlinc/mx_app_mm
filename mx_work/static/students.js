(() => {
  const csrfToken = document.querySelector('meta[name="csrf-token"]').content;
  const activeList = document.querySelector("#active-student-list");
  const inactiveList = document.querySelector("#inactive-student-list");
  const form = document.querySelector("#student-form");
  const formPanel = document.querySelector("#student-add-panel");
  const addButton = document.querySelector("#show-add-student");
  const idInput = document.querySelector("#student-id");
  const teacherInput = document.querySelector("#student-teacher");
  const nameInput = document.querySelector("#student-name");
  const notesInput = document.querySelector("#student-notes");
  const activeInput = document.querySelector("#student-active");
  const saveButton = document.querySelector("#save-student");
  const cancelEditButton = document.querySelector("#cancel-student-edit");
  const formStatus = document.querySelector("#student-form-status");
  const count = document.querySelector("#student-count");
  const appRoot = document.querySelector('meta[name="app-root"]').content.replace(/\/$/, "");
  const appUrl = (path) => `${appRoot}${path}`;
  let students = [];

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

  const resetForm = () => {
    idInput.value = "";
    form.reset();
    activeInput.checked = true;
    saveButton.textContent = "Add student";
    formStatus.textContent = "";
    formPanel.hidden = true;
  };

  const iconButton = (symbol, title, className, action) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = className;
    button.textContent = symbol;
    button.title = title;
    button.setAttribute("aria-label", title);
    button.addEventListener("click", action);
    return button;
  };

  const renderStudent = (student) => {
    const row = document.createElement("div");
    row.className = `student-row${student.active ? "" : " student-inactive"}`;
    const name = document.createElement(student.active ? "a" : "span");
    name.className = "student-name-link";
    name.textContent = student.student;
    if (student.active) {
      name.href = appUrl(`/students/${student.id}/assignments`);
      name.title = `Assignments for ${student.student}`;
    }
    const notes = document.createElement("input");
    notes.type = "text";
    notes.className = "student-inline-note";
    notes.value = student.notes || "";
    notes.maxLength = 1000;
    notes.setAttribute("aria-label", `Notes for ${student.student}`);
    let savedNote = student.notes || "";
    const saveNote = async () => {
      if (notes.value === savedNote) return;
      notes.disabled = true;
      try {
        await requestJson(`/api/students/${student.id}`, "POST", {
          teacher: student.teacher,
          student: student.student,
          notes: notes.value,
          active: student.active,
        });
        savedNote = notes.value;
        student.notes = notes.value;
      } catch (error) {
        notes.value = savedNote;
        formStatus.textContent = error.message;
      } finally {
        notes.disabled = false;
      }
    };
    notes.addEventListener("blur", saveNote);
    notes.addEventListener("keydown", (event) => {
      if (event.key === "Enter") notes.blur();
      if (event.key === "Escape") {
        notes.value = savedNote;
        notes.blur();
      }
    });
    const toggle = iconButton(
      student.active ? "✕" : "✓",
      student.active ? `Disable ${student.student}` : `Enable ${student.student}`,
      `student-icon-button ${student.active ? "disable-student" : "enable-student"}`,
      async () => {
        try {
          await requestJson(`/api/students/${student.id}`, "POST", {
            teacher: student.teacher,
            student: student.student,
            notes: student.notes,
            active: !student.active,
          });
          await loadStudents();
        } catch (error) {
          formStatus.textContent = error.message;
        }
      }
    );
    row.append(name, notes, toggle);
    return row;
  };

  const toColumnFlow = (items) => {
    const leftCount = Math.ceil(items.length / 2);
    const left = items.slice(0, leftCount);
    const right = items.slice(leftCount);
    return left.flatMap((item, index) => right[index] ? [item, right[index]] : [item]);
  };

  const renderStudents = () => {
    const visible = students;
    const active = visible.filter((student) => student.active);
    const inactive = visible.filter((student) => !student.active);
    count.textContent = `${active.length} active · ${inactive.length} inactive`;
    activeList.replaceChildren(...toColumnFlow(active.map(renderStudent)));
    inactiveList.replaceChildren(...toColumnFlow(inactive.map(renderStudent)));
    activeList.querySelectorAll(".student-row").forEach((row, index) => {
      row.classList.toggle("alternate-row", Math.floor(index / 2) % 2 === 1);
    });
    if (!active.length) activeList.innerHTML = '<div class="empty compact-empty">No active students.</div>';
    if (!inactive.length) inactiveList.innerHTML = '<div class="empty compact-empty">No inactive students.</div>';
  };

  const loadStudents = async () => {
    activeList.innerHTML = '<div class="loading">Loading students…</div>';
    inactiveList.replaceChildren();
    try {
      students = (await requestJson("/api/students")).students;
      renderStudents();
    } catch (error) {
      activeList.textContent = error.message;
    }
  };

  addButton.addEventListener("click", () => {
    resetForm();
    formPanel.hidden = false;
    nameInput.focus();
  });
  cancelEditButton.addEventListener("click", resetForm);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    saveButton.disabled = true;
    formStatus.textContent = "Saving…";
    try {
      const url = idInput.value ? `/api/students/${idInput.value}` : "/api/students";
      await requestJson(url, "POST", {
        teacher: teacherInput.value,
        student: nameInput.value.trim(),
        notes: notesInput.value.trim(),
        active: activeInput.checked,
      });
      await loadStudents();
      resetForm();
    } catch (error) {
      formStatus.textContent = error.message;
    } finally {
      saveButton.disabled = false;
    }
  });
  loadStudents();
})();
