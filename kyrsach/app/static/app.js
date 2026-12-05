const statusLabels = {
  no_application: "Карточка",
  draft: "Черновик",
  submitted: "Подано",
  under_review: "На проверке",
  needs_correction: "Доработка",
  enrolled: "Зачислен",
  rejected: "Отказ",
  reserve: "Резерв",
  withdrawn: "Отозвано",
};
const documentLabels = {
  uploaded: "Загружен",
  verified: "Проверен",
  needs_correction: "Нужна доработка",
};
const studyLabels = {
  full_time: "Очная",
  part_time: "Очно-заочная",
  distance: "Заочная",
};
const basisLabels = { budget: "Бюджет", paid: "Платно" };
const historyFieldLabels = {
  profile_created: "Создание карточки",
  application: "Заявление",
  status: "Статус заявления",
  document: "Документ",
  document_status: "Проверка документа",
  last_name: "Фамилия",
  first_name: "Имя",
  middle_name: "Отчество",
  birth_date: "Дата рождения",
  birth_place: "Место рождения",
  gender: "Пол",
  citizenship: "Гражданство",
  passport_series: "Серия паспорта",
  passport_number: "Номер паспорта",
  passport_issued_by: "Кем выдан паспорт",
  passport_issue_date: "Дата выдачи паспорта",
  passport_department_code: "Код подразделения",
  snils: "СНИЛС",
  phone: "Телефон",
  contact_email: "Электронная почта",
  registration_address: "Адрес регистрации",
  residential_address: "Адрес проживания",
  address_same_as_registration: "Адрес проживания совпадает",
  education_document: "Документ об образовании",
  educational_institution: "Учебное заведение",
  graduation_year: "Год окончания",
  individual_achievement_points: "Баллы за достижения",
};
const role = document.body.dataset.role;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function showNotice(message, isError = false) {
  const notice = element("div", message, `notice${isError ? " error" : ""}`);
  document.querySelector("#notice-region").append(notice);
  window.setTimeout(() => notice.remove(), 4800);
}

async function request(path, options = {}) {
  const response = await fetch(path, {
    credentials: "same-origin",
    ...options,
  });
  const contentType = response.headers.get("content-type") || "";
  const result = contentType.includes("application/json")
    ? await response.json()
    : await response.text();
  if (!response.ok) {
    const detail = typeof result === "object" && result !== null
      ? result.detail || "Не удалось выполнить запрос."
      : "Не удалось выполнить запрос.";
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return result;
}

function sendJson(path, method, data) {
  return request(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

function appendCell(row, value, className = "") {
  const cell = element("td", value ?? "", className);
  row.append(cell);
  return cell;
}

function statusBadge(status, labels = statusLabels) {
  return element("span", labels[status] || status, `status-badge status-${status}`);
}

function historyFieldLabel(fieldName) {
  if (fieldName.startsWith("exam_score:")) return `Баллы ЕГЭ: ${fieldName.slice(11)}`;
  return historyFieldLabels[fieldName] || fieldName;
}

function historyValue(fieldName, value) {
  if (fieldName === "status") return statusLabels[value] || value || "—";
  if (fieldName === "document_status") return documentLabels[value] || value || "—";
  return value ?? "—";
}

function showApiError(error) {
  showNotice(error.message || "Произошла ошибка.", true);
}

const authForm = document.querySelector("#auth-form");
if (authForm) {
  authForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const message = document.querySelector("#form-error");
    message.classList.add("d-none");
    try {
      const response = await fetch(authForm.action, {
        method: "POST",
        body: new FormData(authForm),
        credentials: "same-origin",
      });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail || "Проверьте введённые данные.");
      }
      window.location.assign("/");
    } catch (error) {
      message.textContent = error.message;
      message.classList.remove("d-none");
    }
  });
}

function serializeProfile(form) {
  const data = Object.fromEntries(new FormData(form).entries());
  for (const [field, value] of Object.entries(data)) {
    if (value === "") data[field] = null;
  }
  for (const field of ["birth_date", "passport_issue_date", "graduation_year"]) {
    if (!data[field]) data[field] = null;
  }
  if (data.graduation_year !== null) data.graduation_year = Number(data.graduation_year);
  data.address_same_as_registration = form.elements.address_same_as_registration.checked;
  return data;
}

async function initializeApplicant() {
  const profileForm = document.querySelector("#profile-form");
  const applicationRows = document.querySelector("#application-rows");
  const documentRows = document.querySelector("#document-rows");
  const documentFile = document.querySelector("#document-file");
  const scoreList = document.querySelector("#score-list");
  let scores = [];
  let catalog = [];

  function renderScores() {
    scoreList.replaceChildren();
    if (!scores.length) scoreList.append(element("p", "Баллы пока не добавлены.", "empty-state"));
    scores.forEach((score, index) => {
      const row = element("div", undefined, "score-row");
      row.append(element("span", score.subject));
      row.append(element("strong", String(score.score)));
      const remove = element("button", "Убрать", "btn btn-sm btn-outline-secondary");
      remove.type = "button";
      remove.addEventListener("click", () => {
        scores.splice(index, 1);
        renderScores();
      });
      row.append(remove);
      scoreList.append(row);
    });
  }

  function renderApplications(applications) {
    applicationRows.replaceChildren();
    document.querySelector("#application-count").textContent = `Всего: ${applications.length}`;
    const current = applications.find((item) => item.status !== "withdrawn") || applications[0];
    const currentStatus = document.querySelector("#current-status");
    currentStatus.replaceWith(statusBadge(current?.status || "draft"));
    const badge = document.querySelector("header .status-badge");
    badge.id = "current-status";
    if (!applications.length) {
      const row = element("tr");
      appendCell(row, "Заявлений пока нет.", "empty-state").colSpan = 5;
      applicationRows.append(row);
      return;
    }
    applications.forEach((application) => {
      const row = element("tr");
      appendCell(row, String(application.priority));
      appendCell(row, `${application.specialty_code} · ${application.specialty_name}`);
      appendCell(row, `${studyLabels[application.study_form]} · ${basisLabels[application.basis]}`);
      const statusCell = element("td");
      statusCell.append(statusBadge(application.status));
      row.append(statusCell);
      const actionCell = element("td", undefined, "text-nowrap");
      if (["draft", "needs_correction"].includes(application.status)) {
        const submit = element("button", "Подать", "btn btn-sm btn-primary me-1");
        submit.type = "button";
        submit.addEventListener("click", async () => {
          try {
            await request(`/applicant/applications/${application.id}/submit`, { method: "POST" });
            showNotice("Заявление подано.");
            await loadDashboard();
          } catch (error) { showApiError(error); }
        });
        actionCell.append(submit);
      }
      if (!["enrolled", "withdrawn"].includes(application.status)) {
        const withdraw = element("button", "Отозвать", "btn btn-sm btn-outline-secondary");
        withdraw.type = "button";
        withdraw.addEventListener("click", async () => {
          if (!window.confirm("Отозвать заявление?")) return;
          try {
            await request(`/applicant/applications/${application.id}/withdraw`, { method: "POST" });
            showNotice("Заявление отозвано.");
            await loadDashboard();
          } catch (error) { showApiError(error); }
        });
        actionCell.append(withdraw);
      }
      row.append(actionCell);
      applicationRows.append(row);
    });
  }

  function renderDocuments(documents) {
    documentRows.replaceChildren();
    if (!documents.length) {
      const row = element("tr");
      appendCell(row, "Документы пока не загружены.", "empty-state").colSpan = 3;
      documentRows.append(row);
    }
    for (const document of documents) {
      const row = element("tr");
      const titleCell = appendCell(row, document.document_type);
      titleCell.append(element("small", document.original_filename, "d-block text-secondary"));
      if (document.status === "needs_correction" && document.review_comment) {
        titleCell.append(element("small", document.review_comment, "d-block text-danger mt-1"));
      }
      const badgeCell = element("td");
      badgeCell.append(statusBadge(document.status, documentLabels));
      row.append(badgeCell);
      const action = element("td");
      const link = element("a", "Открыть", "table-action");
      link.href = `/applicant/documents/${document.id}`;
      link.target = "_blank";
      link.rel = "noopener";
      action.append(link);
      row.append(action);
      documentRows.append(row);
    }
  }

  function populateProfile(profile) {
    for (const [name, value] of Object.entries(profile)) {
      const field = profileForm.elements.namedItem(name);
      if (!field) continue;
      if (field.type === "checkbox") field.checked = Boolean(value);
      else field.value = value ?? "";
    }
    document.querySelector("#residential-address-wrap").classList.toggle(
      "d-none", profile.address_same_as_registration,
    );
  }

  async function loadDashboard() {
    try {
      const data = await request("/applicant/");
      populateProfile(data.profile);
      renderApplications(data.applications);
      renderDocuments(data.documents);
      scores = data.exam_scores.map(({ subject, score }) => ({ subject, score }));
      renderScores();
      const benefits = document.querySelector("#benefit-list");
      benefits.replaceChildren();
      if (!data.benefits.length) benefits.append(element("p", "Льготы не указаны.", "text-secondary small"));
      for (const benefit of data.benefits) {
        const line = element("div", undefined, "d-flex align-items-center justify-content-between gap-2 py-2 border-bottom");
        const label = element("span", benefit.details ? `${benefit.category} · ${benefit.details}` : benefit.category);
        const remove = element("button", "Удалить", "btn btn-sm btn-outline-secondary");
        remove.type = "button";
        remove.addEventListener("click", async () => {
          try {
            await request(`/applicant/benefits/${benefit.id}`, { method: "DELETE" });
            await loadDashboard();
          } catch (error) { showApiError(error); }
        });
        line.append(label, remove);
        benefits.append(line);
      }
      const appSelect = document.querySelector("#document-application");
      const selected = appSelect.value;
      appSelect.replaceChildren(new Option("Без привязки", ""));
      for (const application of data.applications) {
        appSelect.add(new Option(`${application.priority}. ${application.specialty_name}`, application.id));
      }
      appSelect.value = selected;
    } catch (error) { showApiError(error); }
  }

  function updateProgramOptions() {
    const specialtyId = Number(document.querySelector("#specialty_id").value);
    const item = catalog.find((specialty) => specialty.id === specialtyId);
    const studySelect = document.querySelector("#study_form");
    const basisSelect = document.querySelector("#basis");
    studySelect.replaceChildren();
    for (const option of item?.study_options || []) {
      studySelect.add(new Option(studyLabels[option.study_form], option.study_form));
    }
    const updateBasis = () => {
      const selected = item?.study_options.find((option) => option.study_form === studySelect.value);
      basisSelect.replaceChildren();
      for (const plan of selected?.plans || []) {
        basisSelect.add(new Option(`${basisLabels[plan.basis]} · мест: ${plan.seats}`, plan.basis));
      }
    };
    studySelect.onchange = updateBasis;
    updateBasis();
  }

  document.querySelector("#address_same").addEventListener("change", (event) => {
    document.querySelector("#residential-address-wrap").classList.toggle("d-none", event.target.checked);
  });
  profileForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      await sendJson("/applicant/profile", "PATCH", serializeProfile(profileForm));
      showNotice("Данные сохранены.");
      await loadDashboard();
    } catch (error) { showApiError(error); }
  });
  document.querySelector("#add-score").addEventListener("click", () => {
    const subjectInput = document.querySelector("#score-subject");
    const valueInput = document.querySelector("#score-value");
    const subject = subjectInput.value.trim();
    const score = Number(valueInput.value);
    if (!subject || valueInput.value === "" || score < 0 || score > 100) {
      showNotice("Укажите предмет и балл от 0 до 100.", true);
      return;
    }
    if (scores.some((item) => item.subject.toLocaleLowerCase() === subject.toLocaleLowerCase())) {
      showNotice("Такой предмет уже добавлен.", true);
      return;
    }
    scores.push({ subject, score });
    subjectInput.value = "";
    valueInput.value = "";
    renderScores();
  });
  document.querySelector("#scores-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      await sendJson("/applicant/exam-scores", "PUT", { scores });
      showNotice("Баллы сохранены.");
      await loadDashboard();
    } catch (error) { showApiError(error); }
  });
  document.querySelector("#benefit-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form).entries());
    try {
      await sendJson("/applicant/benefits", "POST", data);
      form.reset();
      showNotice("Льгота добавлена.");
      await loadDashboard();
    } catch (error) { showApiError(error); }
  });
  document.querySelector("#application-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form).entries());
    data.specialty_id = Number(data.specialty_id);
    data.priority = Number(data.priority);
    try {
      await sendJson("/applicant/applications", "POST", data);
      form.reset();
      updateProgramOptions();
      showNotice("Черновик заявления создан.");
      await loadDashboard();
    } catch (error) { showApiError(error); }
  });
  document.querySelector("#document-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    if (!documentFile.files.length) {
      showNotice("Выберите файл документа.", true);
      return;
    }
    const data = new FormData(form);
    if (!data.get("application_id")) data.delete("application_id");
    try {
      await request("/applicant/documents", { method: "POST", body: data });
      form.reset();
      document.querySelector("#document-file-name").textContent = "Файл не выбран";
      showNotice("Документ загружен.");
      await loadDashboard();
    } catch (error) { showApiError(error); }
  });
  documentFile.addEventListener("change", () => {
    document.querySelector("#document-file-name").textContent = documentFile.files[0]?.name || "Файл не выбран";
  });

  try {
    catalog = await request("/applicant/specialties");
    const select = document.querySelector("#specialty_id");
    select.replaceChildren();
    for (const specialty of catalog) {
      select.add(new Option(`${specialty.code} · ${specialty.name}`, specialty.id));
    }
    select.addEventListener("change", updateProgramOptions);
    updateProgramOptions();
  } catch (error) { showApiError(error); }
  await loadDashboard();
}

function staffFilterParams() {
  const formData = new FormData(document.querySelector("#staff-filter-form"));
  const params = new URLSearchParams();
  for (const [key, value] of formData.entries()) {
    if (value !== "") params.set(key, value);
  }
  return params;
}

async function initializeStaff() {
  const filterForm = document.querySelector("#staff-filter-form");
  const rowsNode = document.querySelector("#staff-rows");
  const detailNode = document.querySelector("#applicant-detail");
  const detailModal = bootstrap.Modal.getOrCreateInstance(
    document.querySelector("#applicant-detail-modal"),
  );
  let page = 1;
  let pages = 0;
  let previewId = null;
  let selectedDetail = null;
  let staffCatalog = [];

  async function loadRows() {
    const params = staffFilterParams();
    params.set("page", String(page));
    try {
      const result = await request(`/staff/applicants?${params}`);
      pages = result.pages;
      document.querySelector("#staff-result-count").textContent = `Заявлений: ${result.total}`;
      document.querySelector("#page-indicator").textContent = result.pages ? `Страница ${page} из ${result.pages}` : "Нет результатов";
      document.querySelector("#page-prev").disabled = page <= 1;
      document.querySelector("#page-next").disabled = page >= pages;
      rowsNode.replaceChildren();
      if (!result.items.length) {
        const row = element("tr");
        appendCell(row, "По заданным условиям ничего не найдено.", "empty-state").colSpan = 5;
        rowsNode.append(row);
        return;
      }
      for (const item of result.items) {
        const row = element("tr");
        const person = element("td");
        person.append(element("strong", `${item.last_name} ${item.first_name} ${item.middle_name}`.trim()));
        person.append(element("small", `${item.email} · ${item.phone}`, "d-block text-secondary"));
        row.append(person);
        appendCell(row, `${item.specialty_code} · ${item.specialty_name}`);
        appendCell(row, String(item.total_points), "rating-result");
        const statusCell = element("td");
        statusCell.append(statusBadge(item.status));
        row.append(statusCell);
        const action = element("td");
        const open = element("button", "Открыть", "btn btn-sm btn-outline-secondary");
        open.type = "button";
        open.addEventListener("click", () => loadDetail(item.applicant_id));
        action.append(open);
        row.append(action);
        rowsNode.append(row);
      }
    } catch (error) { showApiError(error); }
  }

  function makeDetailField(label, value) {
    const box = element("div", undefined, "detail-field");
    box.append(element("span", label), element("strong", value || "—"));
    return box;
  }

  function renderProfileEditor(profileId, profile) {
    const fields = [
      ["last_name", "Фамилия", "text"],
      ["first_name", "Имя", "text"],
      ["middle_name", "Отчество", "text"],
      ["birth_date", "Дата рождения", "date"],
      ["birth_place", "Место рождения", "text"],
      ["gender", "Пол", "text"],
      ["citizenship", "Гражданство", "text"],
      ["passport_series", "Серия паспорта", "text"],
      ["passport_number", "Номер паспорта", "text"],
      ["passport_issued_by", "Кем выдан паспорт", "textarea"],
      ["passport_issue_date", "Дата выдачи паспорта", "date"],
      ["passport_department_code", "Код подразделения", "text"],
      ["snils", "СНИЛС", "text"],
      ["phone", "Телефон", "tel"],
      ["contact_email", "Электронная почта", "email"],
      ["registration_address", "Адрес регистрации", "textarea"],
      ["residential_address", "Адрес проживания", "textarea"],
      ["education_document", "Документ об образовании", "text"],
      ["educational_institution", "Учебное заведение", "text"],
      ["graduation_year", "Год окончания", "number"],
      ["individual_achievement_points", "Баллы за достижения", "number"],
    ];
    const form = element("form", undefined, "surface surface-pad mt-3");
    form.append(element("h3", "Личные данные"));
    const grid = element("div", undefined, "row g-2");
    for (const [name, labelText, type] of fields) {
      const wrapper = element("div", undefined, "col-md-6");
      const fieldId = `staff-${name}`;
      const label = element("label", labelText, "form-label");
      label.htmlFor = fieldId;
      const input = type === "textarea"
        ? element("textarea", undefined, "form-control")
        : element("input", undefined, "form-control");
      input.id = fieldId;
      input.name = name;
      if (type !== "textarea") input.type = type;
      if (type === "number") {
        input.min = "0";
        input.max = name === "graduation_year" ? "2100" : "100";
      }
      input.value = profile[name] ?? "";
      if (type === "tel") {
        const inputGroup = element("div", undefined, "input-group");
        const call = element("a", "Позвонить", "btn btn-outline-secondary");
        call.setAttribute("aria-label", "Позвонить абитуриенту");
        const updateCallLink = () => {
          const phoneNumber = input.value.replace(/[^\d+*#]/g, "");
          call.href = phoneNumber ? `tel:${phoneNumber}` : "";
          call.hidden = !phoneNumber;
        };
        input.addEventListener("input", updateCallLink);
        updateCallLink();
        inputGroup.append(input, call);
        wrapper.append(label, inputGroup);
      } else {
        wrapper.append(label, input);
      }
      grid.append(wrapper);
    }
    const addressWrapper = element("div", undefined, "col-12");
    const addressCheckbox = element("input", undefined, "form-check-input");
    addressCheckbox.type = "checkbox";
    addressCheckbox.name = "address_same_as_registration";
    addressCheckbox.id = "staff-address-same";
    addressCheckbox.checked = Boolean(profile.address_same_as_registration);
    addressWrapper.append(addressCheckbox);
    const addressLabel = element("label", "Адрес проживания совпадает", "form-check-label ms-2");
    addressLabel.htmlFor = addressCheckbox.id;
    addressWrapper.append(addressLabel);
    grid.append(addressWrapper);
    form.append(grid);
    const save = element("button", "Сохранить карточку", "btn btn-primary mt-3");
    save.type = "submit";
    form.append(save);
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const data = Object.fromEntries(new FormData(form).entries());
      for (const [field, value] of Object.entries(data)) {
        if (value === "") data[field] = null;
      }
      for (const field of ["birth_date", "passport_issue_date", "graduation_year", "individual_achievement_points"]) {
        if (!data[field]) data[field] = null;
        else if (["graduation_year", "individual_achievement_points"].includes(field)) data[field] = Number(data[field]);
      }
      data.address_same_as_registration = addressCheckbox.checked;
      try {
        await sendJson(`/staff/applicants/${profileId}`, "PATCH", data);
        showNotice("Карточка сохранена.");
        await loadDetail(profileId);
        await loadRows();
      } catch (error) { showApiError(error); }
    });
    return form;
  }

  async function loadDetail(profileId) {
    try {
      selectedDetail = await request(`/staff/applicants/${profileId}`);
      const data = selectedDetail;
      detailNode.replaceChildren();
      const profile = data.profile;
      const title = element("h2", `${profile.last_name || ""} ${profile.first_name || ""} ${profile.middle_name || ""}`.trim() || "Карточка абитуриента");
      detailNode.append(title, element("p", data.email, "text-secondary small"));
      const grid = element("div", undefined, "detail-grid");
      grid.append(
        makeDetailField("Телефон", profile.phone),
        makeDetailField("Дата рождения", profile.birth_date),
        makeDetailField("СНИЛС", profile.snils),
        makeDetailField("Гражданство", profile.citizenship),
        makeDetailField("Адрес регистрации", profile.registration_address),
        makeDetailField("Учебное заведение", profile.educational_institution),
      );
      detailNode.append(grid, renderProfileEditor(profile.id, profile));

      const appSection = element("section", undefined, "section-band");
      appSection.append(element("h3", "Заявления"));
      for (const application of data.applications) {
        const line = element("div", undefined, "d-flex flex-wrap align-items-center justify-content-between gap-2 py-2 border-bottom");
        const desc = element("div", `${application.priority}. ${application.specialty} · ${studyLabels[application.study_form]} · ${basisLabels[application.basis]}`);
        desc.append(element("span", ` ${statusLabels[application.status]}`, "mini-label"));
        line.append(desc);
        const actions = element("div", undefined, "d-flex gap-2");
        if (["reviewer", "manager", "admin"].includes(role)) {
          const statusSelect = element("select", undefined, "form-select form-select-sm");
          statusSelect.setAttribute("aria-label", "Новый статус заявления");
          const options = role === "reviewer"
            ? ["under_review", "needs_correction"]
            : ["under_review", "needs_correction", "reserve", "enrolled", "rejected", "withdrawn"];
          statusSelect.add(new Option("Сменить статус…", ""));
          for (const value of options) statusSelect.add(new Option(statusLabels[value], value));
          const comment = element("input", undefined, "form-control form-control-sm");
          comment.placeholder = "Комментарий";
          comment.setAttribute("aria-label", "Комментарий к статусу");
          comment.maxLength = 1000;
          const update = element("button", "Применить", "btn btn-sm btn-primary");
          update.type = "button";
          update.addEventListener("click", async () => {
            if (!statusSelect.value || !comment.value.trim()) {
              showNotice("Выберите статус и добавьте комментарий.", true);
              return;
            }
            try {
              await sendJson(`/staff/applications/${application.id}/status`, "PATCH", { status: statusSelect.value, comment: comment.value.trim() });
              showNotice("Статус изменён.");
              await loadRows();
              await loadDetail(profile.id);
            } catch (error) { showApiError(error); }
          });
          actions.append(statusSelect, comment, update);
        }
        line.append(actions);
        appSection.append(line);
      }
      detailNode.append(appSection);

      const docSection = element("section", undefined, "section-band");
      docSection.append(element("h3", "Документы"));
      if (!data.documents.length) docSection.append(element("p", "Документы не загружены.", "text-secondary small"));
      for (const document of data.documents) {
        const line = element("div", undefined, "py-2 border-bottom");
        const header = element("div", undefined, "d-flex justify-content-between align-items-start gap-2");
        const label = element("div", `${document.document_type} · ${document.original_filename}`);
        label.append(element("span", ` ${documentLabels[document.status]}`, "mini-label"));
        const download = element("a", "Открыть", "table-action");
        download.href = `/staff/documents/${document.id}`;
        download.target = "_blank";
        download.rel = "noopener";
        header.append(label, download);
        line.append(header);
        if (document.review_comment) line.append(element("small", document.review_comment, "d-block text-danger mt-1"));
        if (["reviewer", "manager", "admin"].includes(role)) {
          const form = element("div", undefined, "d-flex gap-2 mt-2");
          const select = element("select", undefined, "form-select form-select-sm");
          select.add(new Option("Проверен", "verified"));
          select.add(new Option("Нужна доработка", "needs_correction"));
          const comment = element("input", undefined, "form-control form-control-sm");
          comment.placeholder = "Комментарий, если нужна доработка";
          const save = element("button", "Сохранить", "btn btn-sm btn-outline-secondary");
          save.type = "button";
          save.addEventListener("click", async () => {
            try {
              await sendJson(`/staff/documents/${document.id}/review`, "PATCH", { status: select.value, comment: comment.value || null });
              showNotice("Отметка документа сохранена.");
              await loadDetail(profile.id);
            } catch (error) { showApiError(error); }
          });
          form.append(select, comment, save);
          line.append(form);
        }
        docSection.append(line);
      }
      detailNode.append(docSection);

      const historySection = element("section", undefined, "section-band");
      historySection.append(element("h3", "История изменений"));
      if (!data.history.length) historySection.append(element("p", "Записей пока нет.", "text-secondary small"));
      for (const entry of data.history) {
        const change = element("div", undefined, "py-2 border-bottom");
        change.append(element("strong", historyFieldLabel(entry.field_name)));
        change.append(element("span", ` · ${historyValue(entry.field_name, entry.old_value)} → ${historyValue(entry.field_name, entry.new_value)}`, "small text-secondary"));
        change.append(element("small", `${entry.created_at}${entry.comment ? ` · ${entry.comment}` : ""}`, "d-block text-secondary"));
        historySection.append(change);
      }
      detailNode.append(historySection);
      detailModal.show();
    } catch (error) { showApiError(error); }
  }

  filterForm.addEventListener("submit", (event) => {
    event.preventDefault();
    page = 1;
    loadRows();
  });
  document.querySelector("#clear-filters").addEventListener("click", () => {
    filterForm.reset();
    page = 1;
    loadRows();
  });
  document.querySelector("#page-prev").addEventListener("click", () => { page = Math.max(1, page - 1); loadRows(); });
  document.querySelector("#page-next").addEventListener("click", () => { page = Math.min(pages, page + 1); loadRows(); });

  document.querySelector("#show-create-card").addEventListener("click", () => {
    document.querySelector("#card-create-panel").classList.toggle("d-none");
  });
  document.querySelector("#create-applicant-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form).entries());
    for (const field of ["phone", "middle_name"]) {
      if (data[field] === "") data[field] = null;
    }
    try {
      const created = await sendJson("/staff/applicants", "POST", data);
      form.reset();
      document.querySelector("#card-create-panel").classList.add("d-none");
      showNotice("Карточка создана.");
      await loadRows();
      await loadDetail(created.id);
    } catch (error) { showApiError(error); }
  });

  async function loadStaffCatalog() {
    try {
      staffCatalog = await request("/staff/specialties");
      for (const id of ["staff-specialty-filter", "rating-specialty"]) {
        const select = document.getElementById(id);
        if (!select) continue;
        for (const specialty of staffCatalog) select.add(new Option(`${specialty.code} · ${specialty.name}`, specialty.id));
      }
      updateRatingOptions();
    } catch (error) { showApiError(error); }
  }

  function updateRatingOptions() {
    const specialtyId = Number(document.querySelector("#rating-specialty")?.value);
    const specialty = staffCatalog.find((item) => item.id === specialtyId);
    const study = document.querySelector("#rating-form-study");
    const basis = document.querySelector("#rating-basis");
    if (!study || !basis) return;
    study.replaceChildren();
    for (const option of specialty?.study_options || []) study.add(new Option(studyLabels[option.study_form], option.study_form));
    const updateBasis = () => {
      const option = specialty?.study_options.find((item) => item.study_form === study.value);
      basis.replaceChildren();
      for (const plan of option?.plans || []) basis.add(new Option(`${basisLabels[plan.basis]} · мест: ${plan.seats}`, plan.basis));
    };
    study.onchange = updateBasis;
    updateBasis();
  }

  const importForm = document.querySelector("#import-form");
  const importFile = document.querySelector("#import-file");
  importFile.addEventListener("change", () => {
    document.querySelector("#import-file-name").textContent = importFile.files[0]?.name || "Файл не выбран";
  });
  importForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!importFile.files.length) {
      showNotice("Выберите файл импорта.", true);
      return;
    }
    const button = document.querySelector("#confirm-import");
    button.disabled = true;
    previewId = null;
    try {
      const result = await request("/staff/imports/preview", { method: "POST", body: new FormData(importForm) });
      previewId = result.preview_id;
      const previewNode = document.querySelector("#import-preview");
      previewNode.replaceChildren(element("p", `Корректных строк: ${result.valid_rows.length}. Ошибок: ${result.errors.length}.`));
      if (result.valid_rows.length) {
        const table = element("table", undefined, "table table-sm");
        const body = element("tbody");
        for (const rowData of result.valid_rows) {
          const row = element("tr");
          row.append(element("td", String(rowData.row_number)));
          row.append(element("td", rowData.values.email || ""));
          row.append(element("td", `${rowData.values.last_name || ""} ${rowData.values.first_name || ""}`.trim()));
          row.append(element("td", rowData.values.specialty_code || ""));
          body.append(row);
        }
        table.append(body);
        previewNode.append(table);
      }
      if (result.errors.length) {
        const list = element("ul", undefined, "import-errors small");
        for (const error of result.errors) list.append(element("li", `Строка ${error.row_number}: ${error.message}`));
        previewNode.append(list);
      }
      button.disabled = !result.can_confirm;
      showNotice("Предпросмотр сформирован.");
    } catch (error) { showApiError(error); }
  });
  document.querySelector("#confirm-import").addEventListener("click", async () => {
    if (!previewId) return;
    try {
      const result = await request(`/staff/imports/${previewId}/confirm`, { method: "POST" });
      document.querySelector("#confirm-import").disabled = true;
      document.querySelector("#import-preview").replaceChildren(element("p", `Импортировано строк: ${result.imported}.`));
      showNotice("Импорт подтверждён.");
      loadRows();
    } catch (error) { showApiError(error); }
  });

  function exportFile(format) {
    const params = staffFilterParams();
    params.set("format", format);
    window.location.assign(`/staff/export?${params}`);
  }
  document.querySelector("#export-csv")?.addEventListener("click", () => exportFile("csv"));
  document.querySelector("#export-xlsx")?.addEventListener("click", () => exportFile("xlsx"));
  document.querySelector("#rating-specialty")?.addEventListener("change", updateRatingOptions);
  document.querySelector("#rating-form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget).entries());
    try {
      const result = await request(`/staff/rating/${data.specialty_id}?study_form=${encodeURIComponent(data.study_form)}&basis=${encodeURIComponent(data.basis)}`);
      const container = document.querySelector("#rating-results");
      container.replaceChildren();
      const table = element("table", undefined, "table table-sm");
      const head = element("thead");
      const headRow = element("tr");
      for (const label of ["Место", "Абитуриент", "ЕГЭ", "Достижения", "Сумма", "План", "Свободно"]) headRow.append(element("th", label));
      head.append(headRow);
      table.append(head);
      const body = element("tbody");
      for (const applicant of result.applicants) {
        const row = element("tr", undefined, applicant.within_plan ? "table-success" : "");
        for (const value of [applicant.rank, applicant.full_name, applicant.exam_points, applicant.achievement_points, applicant.total_points, applicant.within_plan ? "В плане" : "За планом", applicant.free_seats]) row.append(element("td", String(value)));
        body.append(row);
      }
      table.append(body);
      container.append(element("p", `Мест по плану: ${result.seats}`, "mini-label"), table);
    } catch (error) { showApiError(error); }
  });

  await loadStaffCatalog();
  await loadRows();
}

if (document.body.dataset.page === "applicant") initializeApplicant();
if (document.body.dataset.page === "staff") initializeStaff();
