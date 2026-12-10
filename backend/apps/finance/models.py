"""Semester organizational fee configuration (owner-authorized restricted local development, 25 Nov 2026).

* ``SemesterFeeSchedule`` - exactly one per academic semester (UNIQUE). It holds the explicit
  ``current_approved_revision`` reference: the single unambiguous approved rate for the semester.
* ``SemesterFeeRevision`` - numbered, immutable-once-decided revisions of the full semester fee in
  PHP (Decimal, 2 places). Draft -> Approved -> Superseded, or Draft -> Withdrawn. MySQL has no
  partial unique index, so ``approved_slot`` / ``draft_slot`` are 1 only in that state (UNIQUE with
  the schedule): at most one Approved and one open Draft per semester. CHECK constraints keep the
  lifecycle columns consistent and the amount within 0.00 .. MAX_FEE_AMOUNT.
* ``FinanceAuditLog`` - append-only attributable history (plain entity IDs).

Fee obligations are created only by successful Student Semester Onboarding (WF-05.05 / WF-07.02).
FIN-01/FIN-02 (finance.0003) add the semester collection setting and the obligation's settlement columns
(Unpaid / Partial / Paid, amount paid, settled time). FIN-03 (finance.0004) adds the append-only cash payment
ledger and one receipt per payment; ``apps.finance.payments`` is the only writer of both and of the
settlement columns of a positive obligation. FIN-04 (finance.0005) adds the append-only expense ledger and private
supporting-evidence files (``apps.finance.ledger`` and ``apps.finance.evidence`` are their only writers). FIN-05
(finance.0006) adds the append-only other-revenue ledger, separate from fee payments: it never references an
obligation, so it cannot settle one or be counted as a collection. FIN-06 (finance.0007) adds attributable
reversals of payments, expenses and other revenue (one per original, append-only) and a link from a corrected entry to
the reversal it replaces; originals, receipts and evidence are never changed.
Django Admin provides a framework maintenance path for schedules and draft revisions.
"""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from apps.accounts.fields import CurrentTimestamp, MySQLEnumField, MySQLTimestampField

CURRENCY = "PHP"
MAX_FEE_AMOUNT = Decimal("100000.00")  # sanity bound for one semester fee; not a policy amount
MAX_LEDGER_AMOUNT = Decimal("1000000.00")  # sanity bound for one expense or other-revenue entry; not a policy amount
MAX_EVIDENCE_BYTES = 2 * 1024 * 1024  # one supporting-evidence file (technical bound, not an institutional rule)


class RevisionStatus(models.TextChoices):
    DRAFT = "Draft", "Draft"
    APPROVED = "Approved", "Approved"
    SUPERSEDED = "Superseded", "Superseded"
    WITHDRAWN = "Withdrawn", "Withdrawn"


class SemesterFeeSchedule(models.Model):
    schedule_id = models.AutoField(primary_key=True)
    semester = models.OneToOneField("academic.Semester", db_column="semester_id", on_delete=models.PROTECT,
                                    related_name="fee_schedule")
    current_approved_revision = models.OneToOneField(
        "SemesterFeeRevision", db_column="current_approved_revision_id", on_delete=models.PROTECT, null=True,
        blank=True, related_name="+", editable=False)
    version = models.PositiveIntegerField(default=1, db_default=1)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="created_by", on_delete=models.PROTECT,
                                   related_name="semester_fee_schedules_created", editable=False)
    created_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    updated_at = MySQLTimestampField(db_default=CurrentTimestamp())

    class Meta:
        db_table = "finance_semester_fee_schedules"

    def __str__(self):
        return str(self.semester)


class SemesterFeeRevision(models.Model):
    revision_id = models.AutoField(primary_key=True)
    schedule = models.ForeignKey(SemesterFeeSchedule, db_column="schedule_id", on_delete=models.PROTECT,
                                 related_name="revisions")
    revision_number = models.PositiveIntegerField()
    currency = models.CharField(max_length=3, default=CURRENCY, db_default=CURRENCY)
    amount = models.DecimalField(max_digits=9, decimal_places=2)
    status = MySQLEnumField(max_length=10, choices=RevisionStatus.choices, default=RevisionStatus.DRAFT,
                            db_default=RevisionStatus.DRAFT)
    approved_slot = models.PositiveSmallIntegerField(null=True, blank=True, editable=False)
    draft_slot = models.PositiveSmallIntegerField(null=True, blank=True, editable=False)
    # Required (10..500 characters) for every revision after an approved rate exists.
    change_reason = models.CharField(max_length=500, null=True, blank=True)
    version = models.PositiveIntegerField(default=1, db_default=1)
    configured_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="configured_by", on_delete=models.PROTECT,
                                      related_name="semester_fee_revisions_configured", editable=False)
    configured_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    updated_at = MySQLTimestampField(db_default=CurrentTimestamp())
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="approved_by", on_delete=models.PROTECT,
                                    related_name="semester_fee_revisions_approved", null=True, blank=True,
                                    editable=False)
    approved_at = MySQLTimestampField(null=True, blank=True, editable=False)
    superseded_at = MySQLTimestampField(null=True, blank=True, editable=False)
    withdrawn_at = MySQLTimestampField(null=True, blank=True, editable=False)

    class Meta:
        db_table = "finance_semester_fee_revisions"
        constraints = [
            models.UniqueConstraint(fields=["schedule", "revision_number"], name="finance_fee_revision_number_unique"),
            models.UniqueConstraint(fields=["schedule", "approved_slot"], name="finance_fee_one_approved"),
            models.UniqueConstraint(fields=["schedule", "draft_slot"], name="finance_fee_one_open_draft"),
            models.CheckConstraint(condition=Q(currency=CURRENCY), name="finance_fee_currency_php"),
            models.CheckConstraint(condition=Q(amount__gte=0, amount__lte=MAX_FEE_AMOUNT), name="finance_fee_amount_range"),
            models.CheckConstraint(condition=Q(revision_number__gte=1), name="finance_fee_revision_number_positive"),
            # "IS NOT NULL" terms are explicit: a CHECK passes on NULL (see academic semesters).
            models.CheckConstraint(
                condition=(
                    Q(status=RevisionStatus.DRAFT, draft_slot__isnull=False, draft_slot=1, approved_slot__isnull=True,
                      approved_at__isnull=True, approved_by__isnull=True, superseded_at__isnull=True,
                      withdrawn_at__isnull=True)
                    | Q(status=RevisionStatus.APPROVED, approved_slot__isnull=False, approved_slot=1,
                        draft_slot__isnull=True, approved_at__isnull=False, approved_by__isnull=False,
                        superseded_at__isnull=True, withdrawn_at__isnull=True)
                    | Q(status=RevisionStatus.SUPERSEDED, approved_slot__isnull=True, draft_slot__isnull=True,
                        approved_at__isnull=False, approved_by__isnull=False, superseded_at__isnull=False,
                        withdrawn_at__isnull=True)
                    | Q(status=RevisionStatus.WITHDRAWN, approved_slot__isnull=True, draft_slot__isnull=True,
                        approved_at__isnull=True, approved_by__isnull=True, superseded_at__isnull=True,
                        withdrawn_at__isnull=False)
                ),
                name="finance_fee_revision_lifecycle_consistent"),
        ]


class FinanceAuditLog(models.Model):
    """Append-only, attributable history of finance configuration changes."""

    finance_audit_log_id = models.AutoField(primary_key=True)
    actor_account = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="actor_account_id",
                                      on_delete=models.PROTECT, related_name="finance_audit_actions")
    acting_role_id = models.PositiveIntegerField(null=True, blank=True)
    action = models.CharField(max_length=60)
    entity_type = models.CharField(max_length=30)
    entity_id = models.PositiveIntegerField()
    semester_id = models.PositiveIntegerField(null=True, blank=True)
    old_value = models.JSONField(null=True, blank=True)
    new_value = models.JSONField(null=True, blank=True)
    reason = models.CharField(max_length=40)
    created_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)

    class Meta:
        db_table = "finance_audit_logs"
        indexes = [models.Index(fields=["semester_id", "finance_audit_log_id"], name="finance_audit_semester_idx")]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("Finance audit entries are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Finance audit entries are append-only.")


class ObligationStatus(models.TextChoices):
    # FIN-02 (finance.0003): settlement states. Paid also covers an approved ₱0.00 fee, which is
    # financially settled without any payment transaction. Partial and positive Paid states are reached
    # only through the FIN-03 payment ledger (apps.finance.payments).
    UNPAID = "Unpaid", "Unpaid"
    PARTIAL = "Partial", "Partial"
    PAID = "Paid", "Paid"


class FeeObligation(models.Model):
    """WF-07.02: exactly one full organizational fee obligation per Student semester participation.

    Created only inside successful onboarding finalization (or the evidenced WF11-D14 correction).
    ``amount`` is a snapshot of the approved revision at creation; later fee revisions never change it.

    FIN-02 settlement projection: ``paid_amount``, ``status`` and ``settled_at``. An approved ₱0.00 fee is
    created already Paid (settled at creation, no transaction). Positive amounts are paid only through the
    FIN-03 append-only payment ledger (FeePayment), which changes these columns under this row's lock in the
    payment's own transaction and re-sums the ledger before commit. CHECK constraints keep 0 <= paid_amount <= amount and the status consistent
    with the amounts, so an overpayment or an inconsistent status cannot be stored even by a faulty caller.
    """

    obligation_id = models.AutoField(primary_key=True)
    participation = models.OneToOneField("academic.SemesterParticipation", db_column="participation_id",
                                         on_delete=models.PROTECT, related_name="fee_obligation")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="student_account_id", on_delete=models.PROTECT,
                                related_name="fee_obligations")
    semester = models.ForeignKey("academic.Semester", db_column="semester_id", on_delete=models.PROTECT,
                                 related_name="fee_obligations")
    fee_revision = models.ForeignKey(SemesterFeeRevision, db_column="fee_revision_id", on_delete=models.PROTECT,
                                     related_name="obligations")
    currency = models.CharField(max_length=3, default=CURRENCY, db_default=CURRENCY)
    amount = models.DecimalField(max_digits=9, decimal_places=2)
    status = MySQLEnumField(max_length=7, choices=ObligationStatus.choices, default=ObligationStatus.UNPAID,
                            db_default=ObligationStatus.UNPAID)
    created_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    paid_amount = models.DecimalField(max_digits=9, decimal_places=2, default=Decimal("0.00"),
                                      db_default=Decimal("0.00"), editable=False)
    settled_at = MySQLTimestampField(null=True, blank=True, editable=False)

    class Meta:
        db_table = "finance_fee_obligations"
        constraints = [
            models.UniqueConstraint(fields=["student", "semester"], name="finance_obligation_one_per_student_semester"),
            models.CheckConstraint(condition=Q(currency=CURRENCY), name="finance_obligation_currency_php"),
            models.CheckConstraint(condition=Q(amount__gte=0, amount__lte=MAX_FEE_AMOUNT), name="finance_obligation_amount_range"),
            models.CheckConstraint(condition=Q(paid_amount__gte=0, paid_amount__lte=F("amount")),
                                   name="finance_obligation_paid_within_amount"),
            models.CheckConstraint(
                condition=(Q(status=ObligationStatus.UNPAID, paid_amount=0, amount__gt=0, settled_at__isnull=True)
                           | Q(status=ObligationStatus.PARTIAL, paid_amount__gt=0, paid_amount__lt=F("amount"),
                               settled_at__isnull=True)
                           | Q(status=ObligationStatus.PAID, paid_amount=F("amount"), settled_at__isnull=False)),
                name="finance_obligation_settlement_consistent"),
        ]


class CollectionSetting(models.Model):
    """FIN-01: optional Treasurer-adjusted collection start for one semester.

    Without a row (or with a NULL date) collection opens on the official semester start date. The
    setting never changes the semester's own dates, its fee schedule or any assessed obligation.
    Every change is optimistic-version checked and audited in FinanceAuditLog.
    """

    setting_id = models.AutoField(primary_key=True)
    semester = models.OneToOneField("academic.Semester", db_column="semester_id", on_delete=models.PROTECT,
                                    related_name="collection_setting")
    collection_start_date = models.DateField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1, db_default=1)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="updated_by", on_delete=models.PROTECT,
                                   related_name="collection_settings_updated", editable=False)
    updated_role = models.ForeignKey("access_control.Role", db_column="updated_role_id", on_delete=models.PROTECT,
                                     null=True, blank=True, related_name="+", editable=False)
    created_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    updated_at = MySQLTimestampField(db_default=CurrentTimestamp())

    class Meta:
        db_table = "finance_collection_settings"


class PaymentMethod(models.TextChoices):
    CASH = "Cash", "Cash"  # approved rule: cash only; no gateway, bank or e-wallet integration


class _AppendOnly(models.Model):
    """Posted financial evidence: inserted once, never edited or deleted through the ORM instance API."""

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("Posted financial evidence is append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Posted financial evidence is append-only.")


class FeePayment(_AppendOnly):
    """FIN-03: one attributable cash payment toward one fee obligation (append-only ledger entry).

    Every value is server-resolved: the obligation's student and semester, the authenticated processing
    Treasurer and selected role, the balances read under the obligation lock, the reference and the time.
    ``idempotency_key`` is the client's identity for one confirmation, so a retried request returns this
    payment instead of creating another; a legitimate later payment uses a new key. ``sequence`` (unique per
    obligation) and the balance CHECKs are database-level guards against double posting and overpayment.
    FIN-06 adds attributable reversals that reference these rows without changing them.
    """

    payment_id = models.AutoField(primary_key=True)
    obligation = models.ForeignKey(FeeObligation, db_column="obligation_id", on_delete=models.PROTECT,
                                   related_name="payments", editable=False)
    student = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="student_account_id", on_delete=models.PROTECT,
                                related_name="fee_payments", editable=False)
    semester = models.ForeignKey("academic.Semester", db_column="semester_id", on_delete=models.PROTECT,
                                 related_name="fee_payments", editable=False)
    sequence = models.PositiveSmallIntegerField(editable=False)
    reference = models.CharField(max_length=24, unique=True, editable=False)
    idempotency_key = models.CharField(max_length=36, unique=True, editable=False)
    currency = models.CharField(max_length=3, default=CURRENCY, db_default=CURRENCY, editable=False)
    amount = models.DecimalField(max_digits=9, decimal_places=2, editable=False)
    balance_before = models.DecimalField(max_digits=9, decimal_places=2, editable=False)
    balance_after = models.DecimalField(max_digits=9, decimal_places=2, editable=False)
    method = MySQLEnumField(max_length=4, choices=PaymentMethod.choices, default=PaymentMethod.CASH,
                            db_default=PaymentMethod.CASH, editable=False)
    processed_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="processed_by", on_delete=models.PROTECT,
                                     related_name="fee_payments_processed", editable=False)
    # FIN-06: set only on a corrected payment recorded after a reversal of the same obligation (one per reversal).
    corrects = models.OneToOneField("FeePaymentReversal", db_column="corrects_reversal_id", on_delete=models.PROTECT,
                                    null=True, blank=True, related_name="replacement", editable=False)
    acting_role = models.ForeignKey("access_control.Role", db_column="acting_role_id", on_delete=models.PROTECT,
                                    null=True, blank=True, related_name="+", editable=False)
    recorded_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)

    class Meta:
        db_table = "finance_fee_payments"
        indexes = [models.Index(fields=["semester", "recorded_at"], name="finance_payment_period_idx"),
                   models.Index(fields=["processed_by", "recorded_at"], name="finance_payment_processor_idx")]
        constraints = [
            models.UniqueConstraint(fields=["obligation", "sequence"], name="finance_payment_sequence_unique"),
            models.CheckConstraint(condition=Q(currency=CURRENCY), name="finance_payment_currency_php"),
            models.CheckConstraint(condition=Q(method=PaymentMethod.CASH), name="finance_payment_cash_only"),
            models.CheckConstraint(condition=Q(sequence__gte=1), name="finance_payment_sequence_positive"),
            models.CheckConstraint(condition=Q(amount__gt=0, amount__lte=MAX_FEE_AMOUNT),
                                   name="finance_payment_amount_positive"),
            models.CheckConstraint(
                condition=Q(balance_after__gte=0, balance_before__lte=MAX_FEE_AMOUNT,
                            balance_after=F("balance_before") - F("amount")),
                name="finance_payment_balance_consistent"),
        ]

    def __str__(self):
        return self.reference


class FeeReceipt(_AppendOnly):
    """FIN-03: the one receipt of one payment, created in the payment's own transaction.

    ``receipt_number`` is the Treasurer-entered receipt code exactly as entered (never generated or suggested);
    ``receipt_number_key`` is its upper-case form, UNIQUE across all receipts, so ``or-001`` and ``OR-001``
    cannot both be issued. ``content`` is the immutable snapshot printed on both copies (student, period,
    amount, status after this payment, processing Treasurer) and ``content_sha256`` its canonical digest;
    every view or download renders this snapshot, never current names or assignments. ``signature`` is the
    exact signature version the processing Treasurer authorized for this receipt (NULL: unsigned, printed name
    only); replacing a signature later never changes it.
    """

    receipt_id = models.AutoField(primary_key=True)
    payment = models.OneToOneField(FeePayment, db_column="payment_id", on_delete=models.PROTECT,
                                   related_name="receipt", editable=False)
    receipt_number = models.CharField(max_length=50, editable=False)
    receipt_number_key = models.CharField(max_length=50, unique=True, editable=False)
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="issued_by", on_delete=models.PROTECT,
                                  related_name="fee_receipts_issued", editable=False)
    issued_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    content = models.JSONField(editable=False)
    content_sha256 = models.CharField(max_length=64, editable=False)
    signature = models.ForeignKey("signatures.Signature", db_column="signature_id", on_delete=models.PROTECT,
                                  null=True, blank=True, related_name="+", editable=False)
    signature_sha256 = models.CharField(max_length=64, null=True, blank=True, editable=False)

    class Meta:
        db_table = "finance_fee_receipts"
        constraints = [
            models.CheckConstraint(
                condition=(Q(signature__isnull=True, signature_sha256__isnull=True)
                           | Q(signature__isnull=False, signature_sha256__isnull=False)),
                name="finance_receipt_signature_consistent"),
        ]

    def __str__(self):
        return self.receipt_number


class EvidenceType(models.TextChoices):
    # Decided from the file content (magic bytes and structure), never from a client-declared type or file name.
    PNG = "png", "PNG image"
    JPEG = "jpeg", "JPEG image"
    PDF = "pdf", "PDF document"


class FinanceEvidence(_AppendOnly):
    """FIN-04/05: one private supporting-evidence file (a receipt photo or a scanned document).

    The bytes live in this database row, never in public media storage, and are served only through the
    authorized finance services (``apps.finance.evidence``) with no-store, attachment and sandbox headers. Each
    file belongs to exactly one transaction (one-to-one from the transaction), is validated by content before it is
    stored and never changes: ``sha256`` is checked again on every read.
    """

    evidence_id = models.AutoField(primary_key=True)
    content = models.BinaryField(editable=False)
    file_type = MySQLEnumField(max_length=4, choices=EvidenceType.choices, editable=False)
    byte_size = models.PositiveIntegerField(editable=False)
    sha256 = models.CharField(max_length=64, editable=False)
    width = models.PositiveIntegerField(null=True, blank=True, editable=False)
    height = models.PositiveIntegerField(null=True, blank=True, editable=False)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="uploaded_by", on_delete=models.PROTECT,
                                    related_name="finance_evidence_uploaded", editable=False)
    acting_role = models.ForeignKey("access_control.Role", db_column="acting_role_id", on_delete=models.PROTECT,
                                    null=True, blank=True, related_name="+", editable=False)
    uploaded_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)

    class Meta:
        db_table = "finance_evidence_files"
        constraints = [
            models.CheckConstraint(condition=Q(byte_size__gte=1, byte_size__lte=MAX_EVIDENCE_BYTES),
                                   name="finance_evidence_size_range"),
            models.CheckConstraint(
                condition=(Q(file_type=EvidenceType.PDF, width__isnull=True, height__isnull=True)
                           | Q(file_type__in=[EvidenceType.PNG, EvidenceType.JPEG], width__isnull=False,
                               height__isnull=False, width__gte=1, height__gte=1)),
                name="finance_evidence_dimensions_consistent"),
        ]

    def __str__(self):
        return f"{self.get_file_type_display()} {self.sha256[:12]}"


class ExpenseCategory(models.TextChoices):
    # Proposed set (FIN-04); the institutional category list is unresolved and recorded as an open item.
    SUPPLIES = "supplies", "Supplies"
    EVENTS = "events", "Events and activities"
    TRANSPORTATION = "transportation", "Transportation"
    PRINTING = "printing", "Printing"
    OTHER = "other", "Other"


class FinanceExpense(_AppendOnly):
    """FIN-04: one attributable expense recorded directly by an authorized Treasurer (no routine approval).

    Server-resolved: the reference, the recording Treasurer and selected role, and the time. ``expense_date`` is
    the business date the Treasurer reports; ``recorded_at`` is the server time. Expenses never touch fee
    obligations or settlement. Corrections (FIN-06) append a reversal that references this row without changing
    it; the original description, amount, evidence and responsible account stay as recorded.
    """

    expense_id = models.AutoField(primary_key=True)
    semester = models.ForeignKey("academic.Semester", db_column="semester_id", on_delete=models.PROTECT,
                                 related_name="finance_expenses", editable=False)
    reference = models.CharField(max_length=24, unique=True, editable=False)
    idempotency_key = models.CharField(max_length=36, unique=True, editable=False)
    category = MySQLEnumField(max_length=14, choices=ExpenseCategory.choices, editable=False)
    description = models.CharField(max_length=300, editable=False)
    currency = models.CharField(max_length=3, default=CURRENCY, db_default=CURRENCY, editable=False)
    amount = models.DecimalField(max_digits=9, decimal_places=2, editable=False)
    expense_date = models.DateField(editable=False)
    evidence = models.OneToOneField(FinanceEvidence, db_column="evidence_id", on_delete=models.PROTECT, null=True,
                                    blank=True, related_name="expense", editable=False)
    corrects = models.OneToOneField("FinanceExpenseReversal", db_column="corrects_reversal_id", on_delete=models.PROTECT,
                                    null=True, blank=True, related_name="replacement", editable=False)  # FIN-06
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="recorded_by", on_delete=models.PROTECT,
                                    related_name="finance_expenses_recorded", editable=False)
    acting_role = models.ForeignKey("access_control.Role", db_column="acting_role_id", on_delete=models.PROTECT,
                                    null=True, blank=True, related_name="+", editable=False)
    recorded_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)

    class Meta:
        db_table = "finance_expenses"
        indexes = [models.Index(fields=["semester", "expense_date"], name="finance_expense_period_idx"),
                   models.Index(fields=["recorded_by", "recorded_at"], name="finance_expense_recorder_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(currency=CURRENCY), name="finance_expense_currency_php"),
            models.CheckConstraint(condition=Q(amount__gt=0, amount__lte=MAX_LEDGER_AMOUNT),
                                   name="finance_expense_amount_positive"),
        ]

    def __str__(self):
        return self.reference


class FinanceRevenue(_AppendOnly):
    """FIN-05: other attributable revenue (fundraising, donations, event proceeds...) recorded directly by an
    authorized Treasurer (no routine approval).

    Kept separate from organizational-fee payments: no student, obligation or receipt reference, so it never settles
    an obligation and is never counted as a fee collection (no double counting). Server-resolved: the reference, the
    recording Treasurer and selected role, and the time. Corrections (FIN-06) append a reversal.
    """

    revenue_id = models.AutoField(primary_key=True)
    semester = models.ForeignKey("academic.Semester", db_column="semester_id", on_delete=models.PROTECT,
                                 related_name="finance_revenue", editable=False)
    reference = models.CharField(max_length=24, unique=True, editable=False)
    idempotency_key = models.CharField(max_length=36, unique=True, editable=False)
    source = models.CharField(max_length=120, editable=False)
    description = models.CharField(max_length=300, editable=False)
    currency = models.CharField(max_length=3, default=CURRENCY, db_default=CURRENCY, editable=False)
    amount = models.DecimalField(max_digits=9, decimal_places=2, editable=False)
    revenue_date = models.DateField(editable=False)
    evidence = models.OneToOneField(FinanceEvidence, db_column="evidence_id", on_delete=models.PROTECT, null=True,
                                    blank=True, related_name="revenue", editable=False)
    corrects = models.OneToOneField("FinanceRevenueReversal", db_column="corrects_reversal_id", on_delete=models.PROTECT,
                                    null=True, blank=True, related_name="replacement", editable=False)  # FIN-06
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="recorded_by", on_delete=models.PROTECT,
                                    related_name="finance_revenue_recorded", editable=False)
    acting_role = models.ForeignKey("access_control.Role", db_column="acting_role_id", on_delete=models.PROTECT,
                                    null=True, blank=True, related_name="+", editable=False)
    recorded_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)

    class Meta:
        db_table = "finance_other_revenue"
        indexes = [models.Index(fields=["semester", "revenue_date"], name="finance_revenue_period_idx"),
                   models.Index(fields=["recorded_by", "recorded_at"], name="finance_revenue_recorder_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(currency=CURRENCY), name="finance_revenue_currency_php"),
            models.CheckConstraint(condition=Q(amount__gt=0, amount__lte=MAX_LEDGER_AMOUNT),
                                   name="finance_revenue_amount_positive"),
        ]

    def __str__(self):
        return self.reference


# ---- FIN-06 reversals -------------------------------------------------------------------------------------

REVERSAL_REASON_MAX = 500


class FeePaymentReversal(_AppendOnly):
    """FIN-06: the attributable bookkeeping reversal of one posted cash payment (at most one; UNIQUE payment).

    The original payment, its reference, amount and receipt stay exactly as recorded; the receipt is reported as
    reversed (not valid for the current settlement) without rewriting its printed snapshot. ``paid_before`` and
    ``paid_after`` are the obligation's valid total around the reversal, read under the obligation lock. A
    reversal records a bookkeeping correction only: it does not establish that physical cash was refunded.
    """

    reversal_id = models.AutoField(primary_key=True)
    payment = models.OneToOneField(FeePayment, db_column="payment_id", on_delete=models.PROTECT,
                                   related_name="reversal", editable=False)
    obligation = models.ForeignKey(FeeObligation, db_column="obligation_id", on_delete=models.PROTECT,
                                   related_name="payment_reversals", editable=False)
    semester = models.ForeignKey("academic.Semester", db_column="semester_id", on_delete=models.PROTECT,
                                 related_name="fee_payment_reversals", editable=False)
    reference = models.CharField(max_length=24, unique=True, editable=False)
    idempotency_key = models.CharField(max_length=36, unique=True, editable=False)
    reason = models.CharField(max_length=REVERSAL_REASON_MAX, editable=False)
    currency = models.CharField(max_length=3, default=CURRENCY, db_default=CURRENCY, editable=False)
    amount = models.DecimalField(max_digits=9, decimal_places=2, editable=False)
    paid_before = models.DecimalField(max_digits=9, decimal_places=2, editable=False)
    paid_after = models.DecimalField(max_digits=9, decimal_places=2, editable=False)
    reversed_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="reversed_by", on_delete=models.PROTECT,
                                    related_name="fee_payment_reversals", editable=False)
    acting_role = models.ForeignKey("access_control.Role", db_column="acting_role_id", on_delete=models.PROTECT,
                                    null=True, blank=True, related_name="+", editable=False)
    reversed_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)

    class Meta:
        db_table = "finance_fee_payment_reversals"
        indexes = [models.Index(fields=["semester", "reversed_at"], name="finance_payrev_period_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(currency=CURRENCY), name="finance_payrev_currency_php"),
            models.CheckConstraint(condition=Q(amount__gt=0, amount__lte=MAX_FEE_AMOUNT),
                                   name="finance_payrev_amount_positive"),
            models.CheckConstraint(condition=Q(paid_after__gte=0, paid_after=F("paid_before") - F("amount")),
                                   name="finance_payrev_paid_consistent"),
        ]

    def __str__(self):
        return self.reference


class _LedgerReversal(_AppendOnly):
    """FIN-06: the attributable reversal of one expense or other-revenue entry (at most one per entry)."""

    reversal_id = models.AutoField(primary_key=True)
    reference = models.CharField(max_length=24, unique=True, editable=False)
    idempotency_key = models.CharField(max_length=36, unique=True, editable=False)
    reason = models.CharField(max_length=REVERSAL_REASON_MAX, editable=False)
    currency = models.CharField(max_length=3, default=CURRENCY, db_default=CURRENCY, editable=False)
    amount = models.DecimalField(max_digits=9, decimal_places=2, editable=False)
    acting_role = models.ForeignKey("access_control.Role", db_column="acting_role_id", on_delete=models.PROTECT,
                                    null=True, blank=True, related_name="+", editable=False)
    reversed_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)

    class Meta:
        abstract = True

    def __str__(self):
        return self.reference


class FinanceExpenseReversal(_LedgerReversal):
    expense = models.OneToOneField(FinanceExpense, db_column="expense_id", on_delete=models.PROTECT,
                                   related_name="reversal", editable=False)
    semester = models.ForeignKey("academic.Semester", db_column="semester_id", on_delete=models.PROTECT,
                                 related_name="finance_expense_reversals", editable=False)
    reversed_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="reversed_by", on_delete=models.PROTECT,
                                    related_name="finance_expense_reversals", editable=False)

    class Meta:
        db_table = "finance_expense_reversals"
        indexes = [models.Index(fields=["semester", "reversed_at"], name="finance_exprev_period_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(currency=CURRENCY), name="finance_exprev_currency_php"),
            models.CheckConstraint(condition=Q(amount__gt=0, amount__lte=MAX_LEDGER_AMOUNT),
                                   name="finance_exprev_amount_positive"),
        ]


class FinanceRevenueReversal(_LedgerReversal):
    revenue = models.OneToOneField(FinanceRevenue, db_column="revenue_id", on_delete=models.PROTECT,
                                   related_name="reversal", editable=False)
    semester = models.ForeignKey("academic.Semester", db_column="semester_id", on_delete=models.PROTECT,
                                 related_name="finance_revenue_reversals", editable=False)
    reversed_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="reversed_by", on_delete=models.PROTECT,
                                    related_name="finance_revenue_reversals", editable=False)

    class Meta:
        db_table = "finance_revenue_reversals"
        indexes = [models.Index(fields=["semester", "reversed_at"], name="finance_revrev_period_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(currency=CURRENCY), name="finance_revrev_currency_php"),
            models.CheckConstraint(condition=Q(amount__gt=0, amount__lte=MAX_LEDGER_AMOUNT),
                                   name="finance_revrev_amount_positive"),
        ]
