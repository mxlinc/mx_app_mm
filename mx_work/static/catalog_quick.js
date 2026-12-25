(() => {
  const checkboxes = [
    ...document.querySelectorAll(".catalog-quick-filter-options input"),
  ];
  const topics = [
    ...document.querySelectorAll(".catalog-quick-topic"),
  ];
  const count = document.querySelector("#catalog-quick-filter-count");
  const selectAll = document.querySelector("#quick-select-all");
  const clearAll = document.querySelector("#quick-clear-all");

  const refresh = () => {
    const selected = new Set(
      checkboxes.filter((item) => item.checked).map((item) => item.value)
    );
    topics.forEach((topic) => {
      topic.hidden = !selected.has(topic.dataset.topicIndex);
    });
    count.textContent = `${selected.size} of ${checkboxes.length} selected`;
  };

  checkboxes.forEach((checkbox) => checkbox.addEventListener("change", refresh));
  selectAll.addEventListener("click", () => {
    checkboxes.forEach((checkbox) => {
      checkbox.checked = true;
    });
    refresh();
  });
  clearAll.addEventListener("click", () => {
    checkboxes.forEach((checkbox) => {
      checkbox.checked = false;
    });
    refresh();
  });
  refresh();
})();
