(() => {
  const teacherSelect = document.querySelector("#header-teacher");
  const csrfToken = document.querySelector('meta[name="csrf-token"]').content;
  const appRoot = document.querySelector('meta[name="app-root"]').content.replace(/\/$/, "");
  if (!teacherSelect) return;

  teacherSelect.addEventListener("change", async () => {
    teacherSelect.disabled = true;
    try {
      const response = await fetch(`${appRoot}/api/context/teacher`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrfToken,
        },
        body: JSON.stringify({ teacher: teacherSelect.value }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Teacher could not be changed.");
      if (document.querySelector("#assignment-page")) {
        window.location.assign(`${appRoot}/assignments`);
      } else {
        window.location.reload();
      }
    } catch (error) {
      teacherSelect.disabled = false;
      window.alert(error.message);
    }
  });
})();
