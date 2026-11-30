import unittest
import test_accounts


class PlanningTests(unittest.TestCase):
    setUp = test_accounts.AccountTests.setUp
    tearDown = test_accounts.AccountTests.tearDown
    register = test_accounts.AccountTests.register

    def entry(self, **changes):
        return dict(self.payload, **changes)

    def test_income_history_preserves_old_totals_and_yearly_progress(self):
        self.register(self.alice, "alice")
        self.register(self.bob, "bob")
        self.alice.put("/api/months/2026-11/income", json={"amount": 1000})
        response = self.alice.post("/api/finance/incomes", json=self.entry(amount=500))
        self.assertEqual(response.status_code, 201)
        item_id = response.json()["id"]
        url = f"/api/finance/incomes/{item_id}"
        rows = self.alice.get("/api/finance/months/2026-11/incomes").json()
        self.assertEqual(len(rows), 2)
        self.assertEqual(sum(r["amount"] for r in rows), 1500)
        self.assertEqual(self.alice.get("/api/months/2026-11/summary").json()["income"], 1500)
        self.assertEqual(self.alice.get("/api/years/2026/savings-summary").json()["income"], 1500)
        self.assertEqual(self.bob.get("/api/finance/months/2026-11/incomes").json(), [])
        self.assertEqual(self.bob.put(url, json=self.entry()).status_code, 404)
        self.alice.put(url, json=self.entry(amount=700, expense_date="2026-12-01"))
        self.assertEqual(self.alice.get("/api/months/2026-11/summary").json()["income"], 1000)
        self.assertEqual(self.alice.get("/api/months/2026-12/summary").json()["income"], 700)
        self.assertEqual(self.alice.delete(url).status_code, 204)
        self.assertEqual(self.alice.post("/api/finance/incomes", json=self.entry(amount=0)).status_code, 422)
        self.assertEqual(self.alice.post("/api/finance/incomes", json=self.entry(category="  ")).status_code, 422)

    def test_family_permissions_and_budget_spending(self):
        self.register(self.alice, "alice")
        self.register(self.bob, "bob")
        group = self.alice.post("/api/groups", json={"name": "Family"}).json()["id"]
        suffix = f"?group_id={group}"
        self.assertEqual(self.bob.get("/api/finance/months/2026-11/incomes" + suffix).status_code, 404)
        self.alice.post(f"/api/groups/{group}/invitations", json={"username": "bob"})
        self.bob.post(f"/api/invitations/{group}/accept")
        response = self.alice.post("/api/finance/incomes" + suffix, json=self.entry())
        item_id = response.json()["id"]
        self.assertEqual(self.bob.delete(f"/api/finance/incomes/{item_id}" + suffix).status_code, 403)
        member_id = self.bob.post("/api/finance/incomes" + suffix, json=self.entry()).json()["id"]
        self.assertEqual(self.alice.put(f"/api/finance/incomes/{member_id}" + suffix, json=self.entry(amount=200)).status_code, 200)
        budget = "/api/finance/months/2026-11/budgets" + suffix
        self.assertEqual(self.bob.put(budget, json=self.entry(amount=1000)).status_code, 403)
        self.assertEqual(self.alice.put(budget, json=self.entry(amount=1000)).status_code, 200)
        self.alice.put(budget, json=self.entry(amount=2000))
        self.bob.post("/api/expenses" + suffix, json=self.entry(amount=1700))
        data = self.bob.get(budget).json()
        self.assertFalse(data["can_edit"])
        self.assertEqual(data["items"], [{"category": "Food", "amount": 2000, "spent": 1700}])
        self.assertEqual(self.alice.get("/api/finance/months/2026-11/budgets").json()["items"], [])
        self.assertEqual(self.bob.delete("/api/finance/months/2026-11/budgets/Food" + suffix).status_code, 403)

    def test_recurring_payment_is_clamped_and_idempotent_and_editable(self):
        self.register(self.alice, "alice")
        self.register(self.bob, "bob")
        payload = self.entry(day=31, expense_date="2026-01-01")
        item_id = self.alice.post("/api/finance/recurring", json=payload).json()["id"]
        pay = f"/api/finance/months/2026-02/recurring/{item_id}/pay"
        self.assertEqual(self.bob.post(pay).status_code, 404)
        response = self.alice.post(pay)
        self.assertEqual(response.status_code, 201)
        expense_id = response.json()["expense_id"]
        self.assertEqual(self.alice.post(pay).status_code, 409)
        expenses = self.alice.get("/api/months/2026-02/expenses").json()
        self.assertEqual(len(expenses), 1)
        self.assertEqual(expenses[0]["expense_date"], "2026-02-28")
        self.alice.delete(f"/api/expenses/{expense_id}")
        self.assertFalse(self.alice.get("/api/finance/months/2026-02/recurring").json()[0]["paid"])
        self.assertEqual(self.alice.post(pay).status_code, 201)
        self.alice.put(f"/api/finance/recurring/{item_id}", json=dict(payload, active=False))
        self.assertEqual(self.alice.post(f"/api/finance/months/2026-03/recurring/{item_id}/pay").status_code, 400)
        self.alice.delete(f"/api/finance/recurring/{item_id}")
        self.assertEqual(len(self.alice.get("/api/months/2026-02/expenses").json()), 1)
        self.assertEqual(self.alice.post("/api/finance/recurring", json=self.entry(day=32)).status_code, 422)

    def test_comparison_and_clear_month(self):
        self.register(self.alice, "alice")
        self.alice.post("/api/finance/incomes", json=self.entry(amount=2000, expense_date="2026-01-01"))
        self.alice.put("/api/months/2025-12/income", json={"amount": 1000})
        self.alice.post("/api/expenses", json=self.entry(amount=200, expense_date="2026-01-03"))
        data = self.alice.get("/api/finance/months/2026-01/comparison").json()
        self.assertEqual(data["previous"]["month"], "2025-12")
        self.assertEqual(data["current"]["remaining"], 1800)
        self.assertEqual(data["categories"], [{"category": "Food", "current": 200, "previous": 0}])
        self.alice.put("/api/finance/months/2026-01/budgets", json=self.entry())
        self.alice.delete("/api/months/2026-01")
        self.assertEqual(self.alice.get("/api/months/2026-01/summary").json()["income"], 0)
        self.assertEqual(self.alice.get("/api/finance/months/2026-01/budgets").json()["items"], [])
        self.assertEqual(self.alice.get("/api/finance/months/0000-01/comparison").status_code, 400)
