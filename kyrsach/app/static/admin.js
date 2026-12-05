const adminRoleNames = {
  applicant: "Абитуриент",
  secretary: "Секретарь",
  reviewer: "Проверяющий",
  manager: "Руководитель",
  admin: "Администратор",
};
const adminStudyNames = {
  full_time: "Очная",
  part_time: "Очно-заочная",
  distance: "Заочная",
};
const adminBasisNames = { budget: "Бюджет", paid: "Платно" };
let adminSpecialties = [];

async function loadAdminUsers() {
  const form = document.querySelector("#admin-user-filter");
  const params = new URLSearchParams();
  for (const [key, value] of new FormData(form).entries()) {
    if (value) params.set(key, value);
  }
  const result = await request(`/admin/users?${params}`);
  const rows = document.querySelector("#admin-user-rows");
  rows.replaceChildren();
  if (!result.items.length) {
    const row = element("tr");
    const cell = element("td", "Пользователи не найдены.", "empty-state");
    cell.colSpan = 4;
    row.append(cell);
    rows.append(row);
    return;
  }

  for (const user of result.items) {
    const row = element("tr");
    row.append(element("td", user.email));
    const roleCell = element("td");
    const roleSelect = element("select", undefined, "form-select form-select-sm");
    roleSelect.setAttribute("aria-label", `Роль пользователя ${user.email}`);
    for (const [value, label] of Object.entries(adminRoleNames)) {
      roleSelect.add(new Option(label, value, false, value === user.role));
    }
    roleCell.append(roleSelect);
    row.append(roleCell);
    const stateCell = element("td", user.is_active ? "Активен" : "Отключён");
    row.append(stateCell);
    const actions = element("td", undefined, "text-nowrap");
    const saveRole = element("button", "Сохранить роль", "btn btn-sm btn-outline-secondary me-1");
    saveRole.type = "button";
    saveRole.addEventListener("click", async () => {
      try {
        await sendJson(`/admin/users/${user.id}/role`, "PATCH", { role: roleSelect.value });
        showNotice("Роль сохранена.");
        await loadAdminUsers();
      } catch (error) { showApiError(error); }
    });
    const toggleActive = element(
      "button",
      user.is_active ? "Отключить" : "Включить",
      "btn btn-sm btn-outline-secondary",
    );
    toggleActive.type = "button";
    toggleActive.addEventListener("click", async () => {
      try {
        await sendJson(`/admin/users/${user.id}/active`, "PATCH", { is_active: !user.is_active });
        showNotice("Состояние учётной записи изменено.");
        await loadAdminUsers();
      } catch (error) { showApiError(error); }
    });
    actions.append(saveRole, toggleActive);
    row.append(actions);
    rows.append(row);
  }
}

async function loadAdminSpecialties() {
  adminSpecialties = await request("/admin/specialties");
  const rows = document.querySelector("#specialty-rows");
  rows.replaceChildren();
  const specialtySelects = [
    document.querySelector("#forms-specialty"),
    document.querySelector("#plan-specialty"),
  ];
  for (const select of specialtySelects) select.replaceChildren();

  if (!adminSpecialties.length) {
    const row = element("tr");
    const cell = element("td", "Специальности не добавлены.", "empty-state");
    cell.colSpan = 5;
    row.append(cell);
    rows.append(row);
  }

  for (const specialty of adminSpecialties) {
    for (const select of specialtySelects) {
      select.add(new Option(`${specialty.code} · ${specialty.name}`, specialty.id));
    }
    const row = element("tr");
    const codeCell = element("td");
    const codeInput = element("input", undefined, "form-control form-control-sm");
    codeInput.value = specialty.code;
    codeInput.setAttribute("aria-label", `Код специальности ${specialty.name}`);
    codeCell.append(codeInput);
    row.append(codeCell);
    const nameCell = element("td");
    const nameInput = element("input", undefined, "form-control form-control-sm");
    nameInput.value = specialty.name;
    nameInput.setAttribute("aria-label", `Название специальности ${specialty.code}`);
    nameCell.append(nameInput);
    row.append(nameCell);
    row.append(element("td", specialty.study_forms.map((form) => adminStudyNames[form]).join(", ")));
    row.append(element("td", specialty.is_active ? "Активна" : "Отключена"));
    const actions = element("td", undefined, "text-nowrap");
    const save = element("button", "Сохранить", "btn btn-sm btn-outline-secondary me-1");
    save.type = "button";
    save.addEventListener("click", async () => {
      try {
        await sendJson(`/admin/specialties/${specialty.id}`, "PATCH", {
          code: codeInput.value,
          name: nameInput.value,
        });
        showNotice("Специальность сохранена.");
        await loadAdminSpecialties();
      } catch (error) { showApiError(error); }
    });
    const active = element("button", specialty.is_active ? "Отключить" : "Включить", "btn btn-sm btn-outline-secondary");
    active.type = "button";
    active.addEventListener("click", async () => {
      try {
        await sendJson(`/admin/specialties/${specialty.id}`, "PATCH", {
          is_active: !specialty.is_active,
        });
        showNotice("Состояние специальности изменено.");
        await loadAdminSpecialties();
      } catch (error) { showApiError(error); }
    });
    actions.append(save, active);
    row.append(actions);
    rows.append(row);
  }
  updateSpecialtyFormChoices();
  updatePlanStudyChoices();
}

function updateSpecialtyFormChoices() {
  const specialtyId = Number(document.querySelector("#forms-specialty").value);
  const specialty = adminSpecialties.find((item) => item.id === specialtyId);
  const selectedForms = new Set(specialty?.study_forms || []);
  for (const option of document.querySelector("#forms-list").options) {
    option.selected = selectedForms.has(option.value);
  }
}

function updatePlanStudyChoices() {
  const specialtyId = Number(document.querySelector("#plan-specialty").value);
  const specialty = adminSpecialties.find((item) => item.id === specialtyId);
  const studySelect = document.querySelector("#plan-study");
  studySelect.replaceChildren();
  for (const form of specialty?.study_forms || []) {
    studySelect.add(new Option(adminStudyNames[form], form));
  }
}

async function loadAdminPlans() {
  const plans = await request("/admin/plans");
  const rows = document.querySelector("#plan-rows");
  rows.replaceChildren();
  if (!plans.length) {
    const row = element("tr");
    const cell = element("td", "Планы приёма не добавлены.", "empty-state");
    cell.colSpan = 5;
    row.append(cell);
    rows.append(row);
    return;
  }
  for (const plan of plans) {
    const row = element("tr");
    row.append(element("td", `${plan.specialty_code} · ${plan.specialty_name}`));
    row.append(element("td", adminStudyNames[plan.study_form]));
    row.append(element("td", adminBasisNames[plan.basis]));
    const seatsCell = element("td");
    const seatsInput = element("input", undefined, "form-control form-control-sm plan-seats");
    seatsInput.type = "number";
    seatsInput.min = "0";
    seatsInput.max = "100000";
    seatsInput.value = String(plan.seats);
    seatsInput.setAttribute("aria-label", `Места: ${plan.specialty_name}, ${adminStudyNames[plan.study_form]}, ${adminBasisNames[plan.basis]}`);
    seatsCell.append(seatsInput);
    row.append(seatsCell);
    const actions = element("td", undefined, "text-nowrap");
    const save = element("button", "Сохранить", "btn btn-sm btn-outline-secondary me-1");
    save.type = "button";
    save.addEventListener("click", async () => {
      try {
        await sendJson(`/admin/plans/${plan.id}`, "PATCH", { seats: Number(seatsInput.value) });
        showNotice("План приёма сохранён.");
        await loadAdminPlans();
      } catch (error) { showApiError(error); }
    });
    const remove = element("button", "Удалить", "btn btn-sm btn-outline-danger");
    remove.type = "button";
    remove.addEventListener("click", async () => {
      if (!window.confirm("Удалить план приёма?")) return;
      try {
        await request(`/admin/plans/${plan.id}`, { method: "DELETE" });
        showNotice("План приёма удалён.");
        await loadAdminPlans();
      } catch (error) { showApiError(error); }
    });
    actions.append(save, remove);
    row.append(actions);
    rows.append(row);
  }
}

async function initializeAdmin() {
  const userFilter = document.querySelector("#admin-user-filter");
  userFilter.addEventListener("submit", async (event) => {
    event.preventDefault();
    try { await loadAdminUsers(); } catch (error) { showApiError(error); }
  });
  document.querySelector("#admin-user-create").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form).entries());
    try {
      await sendJson("/admin/users", "POST", data);
      form.reset();
      showNotice("Учётная запись создана.");
      await loadAdminUsers();
    } catch (error) { showApiError(error); }
  });
  document.querySelector("#specialty-create").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form).entries());
    data.study_forms = Array.from(form.elements.study_forms.selectedOptions, (option) => option.value);
    try {
      await sendJson("/admin/specialties", "POST", data);
      form.reset();
      showNotice("Специальность создана.");
      await loadAdminSpecialties();
    } catch (error) { showApiError(error); }
  });
  const formsSelect = document.querySelector("#forms-specialty");
  formsSelect.addEventListener("change", updateSpecialtyFormChoices);
  document.querySelector("#specialty-forms-update").addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = {
      study_forms: Array.from(document.querySelector("#forms-list").selectedOptions, (option) => option.value),
    };
    try {
      await sendJson(`/admin/specialties/${formsSelect.value}/forms`, "PUT", data);
      showNotice("Формы обучения сохранены.");
      await loadAdminSpecialties();
    } catch (error) { showApiError(error); }
  });
  document.querySelector("#plan-specialty").addEventListener("change", updatePlanStudyChoices);
  document.querySelector("#plan-create").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form).entries());
    data.specialty_id = Number(data.specialty_id);
    data.seats = Number(data.seats);
    try {
      await sendJson("/admin/plans", "POST", data);
      form.reset();
      await loadAdminPlans();
      updatePlanStudyChoices();
      showNotice("План приёма создан.");
    } catch (error) { showApiError(error); }
  });

  try {
    await Promise.all([loadAdminUsers(), loadAdminSpecialties(), loadAdminPlans()]);
  } catch (error) { showApiError(error); }
}

if (document.body.dataset.page === "admin") initializeAdmin();
