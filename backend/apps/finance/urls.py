"""Finance routes (all default-off; see apps.finance.api and apps.finance.operations_api)."""

from django.urls import path

from . import api, operations_api as ops

urlpatterns = [
    path("semester-fees/", api.SemesterFeeList.as_view(), name="finance-semester-fees"),
    path("semester-fees/<int:semester_id>/", api.SemesterFeeDetail.as_view(), name="finance-semester-fee"),
    path("semester-fees/<int:semester_id>/draft/", api.SemesterFeeDraft.as_view(), name="finance-semester-fee-draft"),
    path("semester-fees/<int:semester_id>/draft/withdraw/", api.SemesterFeeDraftWithdraw.as_view(),
         name="finance-semester-fee-draft-withdraw"),
    # GET preview (configuration switch) / POST confirmation (also WORKSPACE_SEMESTER_FEE_APPROVAL_ENABLED).
    path("semester-fees/<int:semester_id>/approval/", api.SemesterFeeApproval.as_view(),
         name="finance-semester-fee-approval"),
    path("semester-fees/<int:semester_id>/history/", api.SemesterFeeHistory.as_view(),
         name="finance-semester-fee-history"),
    path("semester-fees/<int:semester_id>/readiness/", api.SemesterFeeReadiness.as_view(),
         name="finance-semester-fee-readiness"),
    # WF-07 FIN-01 overview and collection settings (WORKSPACE_FINANCIAL_OVERVIEW_ENABLED).
    path("operations/periods/", ops.Periods.as_view(), name="finance-ops-periods"),
    path("operations/overview/<int:semester_id>/", ops.Overview.as_view(), name="finance-ops-overview"),
    path("operations/collection-settings/<int:semester_id>/", ops.CollectionSettings.as_view(),
         name="finance-ops-collection-settings"),
    # FIN-02 enrolled students and fee obligation detail (WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED).
    path("operations/students/<int:semester_id>/", ops.EnrolledStudents.as_view(), name="finance-ops-students"),
    path("operations/obligations/<int:obligation_id>/", ops.ObligationDetail.as_view(), name="finance-ops-obligation"),
    # FIN-03 cash payments, receipts and transactions (WORKSPACE_FINANCE_PAYMENTS_ENABLED and the FIN-02 switch).
    path("operations/payments/", ops.RecordPayment.as_view(), name="finance-ops-payments"),
    path("operations/transactions/<int:semester_id>/", ops.Transactions.as_view(), name="finance-ops-transactions"),
    path("operations/receipts/<int:receipt_id>/", ops.ReceiptDetail.as_view(), name="finance-ops-receipt"),
    path("operations/receipts/<int:receipt_id>/signature/", ops.ReceiptSignature.as_view(),
         name="finance-ops-receipt-signature"),
    # FIN-04 expenses and private evidence files (WORKSPACE_FINANCE_EXPENSES_ENABLED and the FIN-01 switch).
    path("operations/expenses/", ops.RecordExpense.as_view(), name="finance-ops-expenses"),
    path("operations/expenses/semester/<int:semester_id>/", ops.ExpenseList.as_view(), name="finance-ops-expense-list"),
    path("operations/expenses/<int:entry_id>/", ops.ExpenseDetail.as_view(), name="finance-ops-expense"),
    path("operations/evidence/<int:evidence_id>/", ops.EvidenceFile.as_view(), name="finance-ops-evidence"),
    # FIN-05 other revenue (WORKSPACE_FINANCE_REVENUE_ENABLED and the FIN-01 switch); evidence uses the route above.
    path("operations/revenue/", ops.RecordRevenue.as_view(), name="finance-ops-revenue"),
    path("operations/revenue/semester/<int:semester_id>/", ops.RevenueList.as_view(), name="finance-ops-revenue-list"),
    path("operations/revenue/<int:entry_id>/", ops.RevenueDetail.as_view(), name="finance-ops-revenue-entry"),
    # FIN-06 reversals (WORKSPACE_FINANCE_CORRECTIONS_ENABLED and the reversed ledger's switches) and the SSG Advisor's
    # redacted transaction summaries (WORKSPACE_FINANCE_CORRECTIONS_ENABLED and the FIN-01 switch).
    path("operations/payments/<int:payment_id>/reversal/", ops.ReversePayment.as_view(),
         name="finance-ops-payment-reversal"),
    path("operations/expenses/<int:entry_id>/reversal/", ops.ReverseExpense.as_view(),
         name="finance-ops-expense-reversal"),
    path("operations/revenue/<int:entry_id>/reversal/", ops.ReverseRevenue.as_view(),
         name="finance-ops-revenue-reversal"),
    path("operations/monitoring/transactions/<int:semester_id>/", ops.MonitorTransactions.as_view(),
         name="finance-ops-monitor-transactions"),
    # FIN-07 the Student's own organizational fee, payments and receipts (WORKSPACE_FINANCE_STUDENT_FEES_ENABLED and
    # the FIN-03 switches; read only).
    # FIN-08 financial reports (WORKSPACE_FINANCE_REPORTS_ENABLED and every FIN-01 to FIN-06 switch; read only).
    path("operations/reports/options/", ops.ReportOptions.as_view(), name="finance-ops-report-options"),
    path("operations/reports/students/", ops.ReportStudents.as_view(), name="finance-ops-report-students"),
    path("operations/reports/<slug:report_type>/", ops.Report.as_view(), name="finance-ops-report"),
    path("my-fees/", ops.MyFees.as_view(), name="finance-my-fees"),
    path("my-fees/receipts/<int:receipt_id>/", ops.MyReceipt.as_view(), name="finance-my-receipt"),
    path("my-fees/receipts/<int:receipt_id>/signature/", ops.MyReceiptSignature.as_view(),
         name="finance-my-receipt-signature"),
]
