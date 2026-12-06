import unittest
import test_accounts


class BalanceTests(unittest.TestCase):
    setUp = test_accounts.AccountTests.setUp
    tearDown = test_accounts.AccountTests.tearDown
    register = test_accounts.AccountTests.register

    def start(self):
        self.register(self.alice, "alice")
        self.register(self.bob, "bob")

    def snapshot(self, month, client=None, suffix=""):
        response = (client or self.alice).get(f"/api/months/{month}/balance{suffix}")
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_goal_capped_at_available_and_not_repeated_on_reads(self):
        self.start()
        self.alice.put("/api/months/2026-11/income", json={"amount": 5000000})
        self.alice.post("/api/expenses", json=dict(self.payload, amount=3000000))
        self.alice.put("/api/months/2026-11/savings-goal", json={"amount": 3000000})
        data = self.snapshot("2026-11")
        self.assertEqual(data["saved_this_month"], 2000000)
        self.assertEqual(data["piggy_total"], 2000000)
        self.assertEqual(data["available_balance"], 0)
        self.assertEqual(self.snapshot("2026-11"), data)
        self.assertEqual(self.snapshot("2026-12")["piggy_total"], 2000000)
        self.assertEqual(self.snapshot("2026-12")["saved_this_month"], 0)
        self.assertEqual(self.snapshot("2026-11", self.bob)["piggy_total"], 0)

    def test_rollover_without_salary_and_no_automatic_pig_withdrawal(self):
        self.start()
        self.alice.put("/api/months/2026-11/income", json={"amount": 8000000})
        self.alice.put("/api/months/2026-11/savings-goal", json={"amount": 3000000})
        self.alice.post("/api/expenses", json=dict(self.payload, amount=1000000, expense_date="2026-12-02"))
        data = self.snapshot("2026-12")
        self.assertEqual(data["carry_in"], 5000000)
        self.assertEqual(data["available_balance"], 4000000)
        self.assertEqual(data["piggy_total"], 3000000)
        summary = self.alice.get("/api/months/2026-12/summary").json()
        self.assertEqual(summary["remaining"], -1000000)  # Monthly comparison is unchanged.
        self.assertEqual(summary["available_balance"], 4000000)
        self.alice.post("/api/expenses", json=dict(self.payload, amount=6000000, expense_date="2027-01-01"))
        self.assertEqual(self.snapshot("2027-01")["available_balance"], -2000000)
        self.assertEqual(self.snapshot("2027-01")["piggy_total"], 3000000)
        self.assertEqual(self.snapshot("2027-01")["saved_this_month"], 0)

    def test_opening_balance_boundary_and_actual_income_entries(self):
        self.start()
        self.alice.put("/api/months/2026-10/income", json={"amount": 9999999})
        self.alice.put("/api/months/2026-11/opening-balance", json={"amount": 5000000})
        self.alice.post("/api/finance/incomes", json=dict(self.payload, amount=1000000))
        self.alice.put("/api/months/2026-11/savings-goal", json={"amount": 3000000})
        data = self.snapshot("2026-11")
        self.assertEqual(data["carry_in"], 5000000)
        self.assertEqual(data["saved_this_month"], 3000000)
        self.assertEqual(data["available_balance"], 3000000)
        self.assertFalse(self.snapshot("2026-10")["balance_started"])
        self.alice.put("/api/months/2026-11/opening-balance", json={"amount": 4000000})
        self.assertEqual(self.snapshot("2026-11")["available_balance"], 2000000)
        self.alice.delete("/api/months/2026-11/opening-balance")
        self.assertEqual(self.snapshot("2026-11")["available_balance"], 7999999)
        self.assertEqual(self.alice.put("/api/months/2026-11/opening-balance", json={"amount": -1}).status_code, 422)

    def test_annual_goal_not_deducted_again_and_history_recalculates(self):
        self.start()
        self.alice.put("/api/months/2026-11/income", json={"amount": 5000000})
        self.alice.put("/api/months/2026-11/savings-goal", json={"amount": 3000000})
        self.alice.put("/api/years/2026/savings-goal", json={"amount": 20000000})
        annual = self.alice.get("/api/years/2026/savings-summary").json()
        self.assertEqual(annual["saved_this_year"], 3000000)
        self.assertEqual(annual["piggy_total"], 3000000)
        self.assertEqual(annual["available_balance"], 2000000)
        expense = self.alice.post("/api/expenses", json=dict(self.payload, amount=4000000)).json()
        self.assertEqual(self.snapshot("2026-12")["piggy_total"], 1000000)
        self.alice.delete(f"/api/expenses/{expense['id']}")
        self.assertEqual(self.snapshot("2026-12")["piggy_total"], 3000000)
        self.alice.delete("/api/months/2026-11")
        self.assertEqual(self.snapshot("2026-12")["piggy_total"], 0)

    def test_group_opening_balance_permissions_and_scopes(self):
        self.start()
        group = self.alice.post("/api/groups", json={"name": "Family"}).json()["id"]
        suffix = f"?group_id={group}"
        url = "/api/months/2026-11/opening-balance" + suffix
        self.assertEqual(self.bob.put(url, json={"amount": 1}).status_code, 404)
        self.alice.post(f"/api/groups/{group}/invitations", json={"username": "bob"})
        self.bob.post(f"/api/invitations/{group}/accept")
        self.assertEqual(self.bob.put(url, json={"amount": 1}).status_code, 403)
        self.assertEqual(self.alice.put(url, json={"amount": 5000000}).status_code, 200)
        self.bob.post("/api/finance/incomes" + suffix, json=dict(self.payload, amount=1000000))
        self.alice.put("/api/months/2026-11/savings-goal" + suffix, json={"amount": 3000000})
        data = self.snapshot("2026-12", self.bob, suffix)
        self.assertEqual(data["piggy_total"], 3000000)
        self.assertEqual(data["available_balance"], 3000000)
        self.assertFalse(data["can_edit_opening_balance"])
        self.assertEqual(self.bob.delete(url).status_code, 403)
        self.assertEqual(self.snapshot("2026-12")["available_balance"], 0)
        self.alice.delete("/api/months/2026-11" + suffix)
        self.assertEqual(self.snapshot("2026-12", self.alice, suffix)["available_balance"], 5000000)
