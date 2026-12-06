(() => {
  const $ = id => document.getElementById(id);
  let version = 0, ready = false;
  const locks = locked => {
    for (const id of ["openingBalanceMonth", "openingBalanceAmount", "saveOpeningBalance", "removeOpeningBalance"]) $(id).disabled = locked;
  };
  document.addEventListener("click", async event => {
    if (!event.target.closest("#openBalanceSettings")) return;
    const request = ++version, account = accountVersion, month = monthPicker.value, ledger = ledgerPicker.value;
    ready = false;
    $("balanceSettingsForm").reset(); $("balanceSettingsForm").classList.add("hidden");
    $("balanceLoadStatus").textContent = "Đang tải số dư…";
    $("balanceScope").textContent = `${selectedGroup()?.name || "Cá nhân"} · ${month.split("-").reverse().join("/")}`;
    try {
      const data = await api(`/api/months/${month}/balance`, {cache: "no-store"});
      if (request !== version || account !== accountVersion || ledger !== ledgerPicker.value || month !== monthPicker.value) return;
      $("balanceLoadStatus").textContent = data.can_edit_opening_balance ? "Nếu chưa đặt số dư đầu kỳ, ứng dụng tính từ toàn bộ lịch sử đã ghi." : "Chỉ chủ nhóm được thay đổi số dư đầu kỳ của gia đình.";
      $("balanceSettingsForm").classList.toggle("hidden", !data.can_edit_opening_balance);
      $("openingBalanceMonth").value = data.opening_balance?.month || data.history[0]?.month || month;
      MoneyInput.set($("openingBalanceAmount"), data.opening_balance?.amount ?? 0);
      $("removeOpeningBalance").classList.toggle("hidden", !data.opening_balance);
      ready = data.can_edit_opening_balance;
    } catch (error) { if (request === version) $("balanceLoadStatus").textContent = `Không tải được số dư: ${error.message}. Đóng và mở lại để thử lại.`; }
  });
  $("balanceSettingsDialog").addEventListener("close", () => { version++; ready = false; });
  $("balanceSettingsForm").addEventListener("submit", async event => {
    event.preventDefault();
    if (!ready || !FieldErrors.validate(event.target)) return;
    if (!/^\d{4}-(0[1-9]|1[0-2])$/.test($("openingBalanceMonth").value)) {
      FieldErrors.set($("openingBalanceMonth"), "Chọn tháng bắt đầu hợp lệ."); return;
    }
    locks(true);
    try {
      await api(`/api/months/${$("openingBalanceMonth").value}/opening-balance`, {method: "PUT", body: JSON.stringify({amount: MoneyInput.parse($("openingBalanceAmount"))})});
      $("balanceSettingsDialog").close(); await loadAll(); showToast("Đã lưu số dư đầu kỳ và tính lại tiền chuyển tiếp.");
    } catch (error) { FieldErrors.report(error, {amount: $("openingBalanceAmount")}, $("openingBalanceAmount")); }
    finally { locks(false); }
  });
  $("removeOpeningBalance").addEventListener("click", async () => {
    if (!ready || !await confirmDelete("Bỏ số dư đầu kỳ và tính lại từ toàn bộ lịch sử thu chi? Dữ liệu thu chi vẫn được giữ.")) return;
    locks(true);
    try {
      await api(`/api/months/${monthPicker.value}/opening-balance`, {method: "DELETE"});
      $("balanceSettingsDialog").close(); await loadAll(); showToast("Đã tính lại số dư từ toàn bộ lịch sử.");
    } catch (error) { FieldErrors.report(error, {}, $("openingBalanceAmount")); }
    finally { locks(false); }
  });
})();
