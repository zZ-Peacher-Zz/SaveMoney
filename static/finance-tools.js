(() => {
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const scope = () => `${monthPicker.value.split("-").reverse().join("/")} · ${selectedGroup()?.name || "Cá nhân"}`;
  const base = () => `/api/finance/months/${monthPicker.value}`;
  let incomeEdit = null, recurringEdit = null, recurringRows = [];
  const requests = {};
  function currentKey() { return `${accountVersion}:${ledgerPicker.value}:${monthPicker.value}`; }
  const actions = (kind, id) => `<div class="finance-row-actions"><button type="button" class="button ghost" data-finance="${kind}-edit" data-id="${id}">Sửa</button><button type="button" class="button ghost" data-finance="${kind}-delete" data-id="${id}">Xóa</button></div>`;
  async function loadList(target, url, render) {
    const node = $(target), key = currentKey(), version = (requests[target] || 0) + 1;
    requests[target] = version;
    node.textContent = "Đang tải…";
    try {
      const data = await api(url, {cache: "no-store"});
      if (requests[target] !== version || key !== currentKey()) return;
      render(data);
    } catch (error) { if (requests[target] === version && key === currentKey()) node.textContent = `Không tải được dữ liệu: ${error.message}. Đóng và mở lại để thử lại.`; }
  }
  function describe(dialog) { $(dialog).querySelector(".finance-scope").textContent = scope(); }
  let incomeRows = [], budgetRows = [];
  function loadIncome() {
    describe("incomeHistoryDialog");
    return loadList("incomeHistoryList", `${base()}/incomes`, rows => {
      incomeRows = rows;
      $("incomeHistoryList").innerHTML = `<p><strong>Tổng: ${money(rows.reduce((s, r) => s + r.amount, 0))}</strong></p>` + (rows.map(r => `<article class="finance-row"><div><strong>${esc(r.source)}</strong><p>${esc(r.date.split("-").reverse().join("/"))} · ${esc(r.username)}</p><small>${esc(r.note)}</small></div><strong>${money(r.amount)}</strong>${r.can_edit ? actions("income", `${r.legacy ? "old-" : ""}${r.id}`) : ""}</article>`).join("") || "<p>Chưa có thu nhập trong tháng này.</p>");
    });
  }
  function resetIncome() {
    incomeEdit = null;
    $("incomeForm").reset();
    for (const id of ["incomeDate", "incomeSource", "incomeNote"]) {
      $(id).disabled = false;
      $(id + "Field").classList.remove("hidden");
    }
    $("incomeDate").value = defaultDate();
    $("incomeInput").dataset.minAmount = "1";
    MoneyInput.set($("incomeInput"), "");
    $("incomeTitle").textContent = "Thêm thu nhập";
    $("incomePeriod").textContent = scope();
    $("incomeLoadStatus").textContent = "Mỗi lần thêm là một khoản thu riêng, được cộng vào thu nhập tổng.";
  }
  function editIncome(row) {
    $("incomeHistoryDialog").addEventListener("close", () => {
      $("openIncomeDialog").click();
      incomeEdit = row;
      $("incomeTitle").textContent = "Sửa thu nhập";
      $("incomeDate").value = row.date;
      $("incomeSource").value = row.source;
      $("incomeNote").value = row.note || "";
      $("incomeInput").dataset.minAmount = row.legacy ? "0" : "1";
      MoneyInput.set($("incomeInput"), row.amount);
      $("incomeLoadStatus").textContent = "Lưu sẽ cập nhật khoản này, không cộng thêm khoản mới.";
      if (row.legacy) for (const id of ["incomeDate", "incomeSource", "incomeNote"]) {
        $(id).disabled = true; $(id + "Field").classList.add("hidden");
      }
    }, {once: true});
    $("incomeHistoryDialog").close();
  }
  $("incomeForm").addEventListener("submit", async event => {
    event.preventDefault();
    if (!FieldErrors.validate(event.target)) return;
    if (!incomeEdit?.legacy && !$("incomeDate").value.startsWith(monthPicker.value)) {
      FieldErrors.set($("incomeDate"), "Chọn ngày thuộc tháng đang xem."); return;
    }
    const row = incomeEdit;
    const url = row ? `/api/finance/${row.legacy ? "legacy-incomes" : "incomes"}/${row.id}` : "/api/finance/incomes";
    const payload = {amount: MoneyInput.parse($("incomeInput")), expense_date: $("incomeDate").value, category: $("incomeSource").value.trim(), note: $("incomeNote").value.trim() || null};
    const button = $("saveIncomeBtn"); button.disabled = true;
    try {
      await api(url, {method: row ? "PUT" : "POST", body: JSON.stringify(payload)});
      $("incomeDialog").close(); await loadAll(); showToast("Đã lưu khoản thu nhập.");
    } catch (error) { FieldErrors.report(error, {amount: $("incomeInput"), category: $("incomeSource"), expense_date: $("incomeDate"), note: $("incomeNote")}, $("incomeInput")); }
    finally { button.disabled = false; }
  });
  for (const id of ["budgetCategory", "recurringCategory"]) $(id).innerHTML = $("categoryInput").innerHTML;
  function loadBudgets() {
    describe("budgetsDialog");
    $("budgetForm").classList.add("hidden");
    return loadList("budgetsList", `${base()}/budgets`, data => {
      budgetRows = data.items;
      $("budgetForm").classList.toggle("hidden", !data.can_edit);
      $("budgetsList").innerHTML = data.items.map(r => {
        const pct = r.spent / r.amount * 100;
        return `<article class="finance-row ${pct >= 100 ? "finance-over" : pct >= 80 ? "finance-warn" : ""}"><strong>${esc(r.category)}</strong><p>${money(r.spent)} / ${money(r.amount)} · ${Math.round(pct)}%</p><progress max="100" value="${Math.min(100, pct)}" aria-label="${esc(r.category)}"></progress><small>${pct >= 100 ? `Vượt/đạt hạn mức · Chênh lệch ${money(r.spent-r.amount)}` : `Còn ${money(r.amount-r.spent)}${pct >= 80 ? " · Sắp chạm hạn mức" : ""}`}</small>${data.can_edit ? actions("budget", encodeURIComponent(r.category)) : ""}</article>`;
      }).join("") || "<p>Chưa đặt hạn mức cho tháng này.</p>";
    });
  }
  $("budgetForm").addEventListener("submit", event => {
    event.preventDefault();
    saveForm(event.target, `${base()}/budgets`, "PUT", {expense_date: `${monthPicker.value}-01`, category: $("budgetCategory").value, amount: MoneyInput.parse($("budgetAmount"))}, loadBudgets, {amount: $("budgetAmount"), category: $("budgetCategory")});
  });
  function resetRecurring() {
    recurringEdit = null; $("recurringForm").reset();
    $("recurringFormTitle").textContent = "Thêm khoản định kỳ";
    $("cancelRecurringEdit").classList.add("hidden");
  }
  $("cancelRecurringEdit").addEventListener("click", resetRecurring);
  function loadRecurring() {
    describe("recurringDialog");
    return loadList("recurringList", `${base()}/recurring`, rows => {
      recurringRows = rows;
      $("recurringList").innerHTML = rows.map(r => `<article class="finance-row"><strong>${esc(r.note || r.category)}</strong><p>${money(r.amount)} · ${esc(r.category)} · Ngày ${r.day}</p><small>${r.paid ? "Đã thanh toán" : !r.active ? "Tạm dừng" : `Hạn ${r.due_date.split("-").reverse().join("/")}`}</small>${r.can_edit ? `${actions("recurring", r.id)}${r.active && !r.paid ? `<button class="button primary" type="button" data-finance="recurring-pay" data-id="${r.id}">Xác nhận thanh toán</button>` : ""}` : ""}</article>`).join("") || "<p>Chưa có khoản định kỳ trong tháng này.</p>";
    });
  }
  $("recurringForm").addEventListener("submit", event => {
    event.preventDefault();
    saveForm(event.target, `/api/finance/recurring${recurringEdit ? `/${recurringEdit}` : ""}`, recurringEdit ? "PUT" : "POST", {expense_date: `${monthPicker.value}-01`, category: $("recurringCategory").value, amount: MoneyInput.parse($("recurringAmount")), day: Number($("recurringDay").value), note: $("recurringNote").value.trim() || null, active: $("recurringActive").checked}, async () => {resetRecurring(); await loadRecurring();}, {amount: $("recurringAmount"), day: $("recurringDay"), category: $("recurringCategory"), note: $("recurringNote")});
  });
  async function saveForm(form, url, method, payload, reload, fields) {
    if (!FieldErrors.validate(form)) return;
    const button = form.querySelector('[type="submit"]'); button.disabled = true;
    try { await api(url, {method, body: JSON.stringify(payload)}); await reload(); showToast("Đã lưu thay đổi."); }
    catch (error) { FieldErrors.report(error, fields, Object.values(fields)[0]); }
    finally { button.disabled = false; }
  }
  function loadComparison() {
    describe("comparisonDialog");
    if (!/^\d{4}-\d{2}$/.test($("comparisonMonth").value)) return;
    return loadList("comparisonContent", `${base()}/comparison?compare=${$("comparisonMonth").value}`, data => {
      const a = data.current, b = data.previous;
      const change = (x, y) => `${x >= y ? "+" : "−"}${money(Math.abs(x-y))} · ${y === 0 ? (x === 0 ? "Không đổi" : "Chưa có cơ sở %") : `${((x-y)/Math.abs(y)*100).toFixed(1)}%`}`;
      $("comparisonContent").innerHTML = `<p>${esc(a.month)} so với ${esc(b.month)}</p>` + [["Thu nhập", a.income, b.income], ["Chi tiêu", a.total_expense, b.total_expense], ["Chênh lệch thu chi", a.remaining, b.remaining]].map(([name, x, y]) => `<article class="finance-row"><strong>${name}</strong><p>${money(x)} / ${money(y)}</p><small>${change(x,y)}</small></article>`).join("") + "<h3>Chi tiêu theo danh mục</h3>" + (data.categories.map(r => `<article class="finance-row"><strong>${esc(r.category)}</strong><p>${money(r.current)} / ${money(r.previous)}</p><small>${change(r.current,r.previous)}</small></article>`).join("") || "<p>Hai tháng chưa có khoản chi.</p>");
    });
  }
  $("comparisonMonth").addEventListener("change", loadComparison);
  document.addEventListener("click", async event => {
    const opener = event.target.closest("button")?.id;
    if (opener === "openIncomeDialog") resetIncome();
    if (opener === "openIncomeHistory") loadIncome();
    if (opener === "openBudgets") { $("budgetForm").reset(); loadBudgets(); }
    if (opener === "openRecurring") { resetRecurring(); loadRecurring(); }
    if (opener === "openComparison") {
      const [y,m] = monthPicker.value.split("-").map(Number);
      $("comparisonMonth").value = m === 1 ? `${y-1}-12` : `${y}-${String(m-1).padStart(2,"0")}`;
      loadComparison();
    }
    const button = event.target.closest("[data-finance]"); if (!button) return;
    const action = button.dataset.finance, id = button.dataset.id;
    if (action === "income-edit") { editIncome(incomeRows.find(r => `${r.legacy ? "old-" : ""}${r.id}` === id)); return; }
    if (action === "budget-edit") {
      $("budgetCategory").value = decodeURIComponent(id);
      MoneyInput.set($("budgetAmount"), budgetRows.find(r => r.category === decodeURIComponent(id)).amount);
      $("budgetAmount").focus(); return;
    }
    if (action === "recurring-edit") {
      const r = recurringRows.find(r => r.id === Number(id)); recurringEdit = r.id;
      $("recurringCategory").value = r.category; MoneyInput.set($("recurringAmount"), r.amount);
      $("recurringDay").value = r.day; $("recurringNote").value = r.note || ""; $("recurringActive").checked = r.active;
      $("recurringFormTitle").textContent = "Sửa khoản định kỳ"; $("cancelRecurringEdit").classList.remove("hidden"); $("recurringAmount").focus(); return;
    }
    if (button.disabled) return;
    button.disabled = true;
    try {
      if (action.endsWith("-delete")) {
        if (!await confirmDelete("Xóa mục này? Khoản chi định kỳ đã thanh toán vẫn được giữ trong lịch sử.")) return;
        if (action === "income-delete") {
          const legacy = id.startsWith("old-");
          await api(`/api/finance/${legacy ? "legacy-incomes" : "incomes"}/${legacy ? id.slice(4) : id}`, {method: legacy ? "PUT" : "DELETE", ...(legacy ? {body: JSON.stringify({amount: 0})} : {})});
          await loadIncome(); await loadAll();
        } else if (action === "budget-delete") { await api(`${base()}/budgets/${id}`, {method: "DELETE"}); await loadBudgets(); }
        else { await api(`/api/finance/recurring/${id}`, {method: "DELETE"}); resetRecurring(); await loadRecurring(); }
      } else if (action === "recurring-pay") {
        await api(`${base()}/recurring/${id}/pay`, {method: "POST"}); await loadRecurring(); await loadAll(); showToast("Đã ghi khoản thanh toán vào lịch sử.");
      }
    } catch (error) { showToast(error.message); }
    finally { button.disabled = false; }
  });
})();
