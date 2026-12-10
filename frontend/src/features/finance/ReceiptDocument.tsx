/** WF-07 FIN-03 Treasurer acknowledgement receipt: the original SSG Finance Treasurer receipt (Treasurer's Copy, a
 * dashed cut line, Owner's Copy). Both copies render exactly the immutable snapshot the server stored with the
 * receipt; nothing here is recomputed from live records. The paper keeps fixed colours in every appearance.
 *
 * FIN-06: when the server reports the payment as reversed, each copy also carries a REVERSED mark naming the reversal,
 * in the empty space beside the signature block, so every field keeps its place and the receipt keeps its height (the
 * PDF page scale and one-page print are unchanged). The mark is not part of the stored snapshot (receipt number, fields
 * and signature are unchanged) and is drawn on screen, in print and in the PDF. A valid receipt renders the original
 * design with no mark. */
import type { ReactNode } from 'react';
import { formatDateTime } from '../academic/academicStyles.ts';
import type { Receipt, ReceiptContent } from './financialOperationsApi.ts';
import { receiptAmount, receiptDate } from './receiptFormat.ts';

type Reversal = Receipt['validity']['reversal'];

const COPIES = ["Treasurer's Copy", "Owner's Copy"] as const;

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <div className="rp-field"><span className="rp-field-label">{label}</span><span className="rp-field-value">{children}</span></div>;
}

/** Unrotated and opaque, so the PDF painter (backgrounds, solid borders, text) reproduces it exactly. */
function ReversedMark({ reversal }: { reversal: NonNullable<Reversal> }) {
  return <div className="rp-reversed">
    <div className="rp-reversed-mark">REVERSED</div>
    <div className="rp-reversed-detail">Reversal {reversal.reference}</div>
    <div className="rp-reversed-detail">on {formatDateTime(reversal.reversed_at)}</div>
    <div className="rp-reversed-detail">Not valid for the current settlement</div>
  </div>;
}

function ReceiptCopy({ content, copy, signatureUrl, reversal }: {
  content: ReceiptContent; copy: (typeof COPIES)[number]; signatureUrl: string | null; reversal: Reversal;
}) {
  return <div className="receipt-paper" data-copy={copy === COPIES[0] ? 'treasurer' : 'owner'}>
    <div className="rp-header">
      <div className="rp-org">SUPREME STUDENT GOVERNMENT</div>
      <div className="rp-campus">Cebu Technological University - Ginatilan Campus</div>
      <hr className="rp-divider" />
      <div className="rp-type">Organization Fee</div>
      <div className="rp-copy">({copy})</div>
    </div>
    <div className="rp-meta">
      <div><span className="rp-meta-label">Receipt No. </span><span className="rp-meta-value rp-receipt-number">{content.receipt_number}</span></div>
      <div><span className="rp-meta-label">Date </span><span className="rp-meta-value">{receiptDate(content.date)}</span></div>
    </div>
    <div className="rp-section-title">Acknowledgement Receipt</div>
    <Field label="Name:">{content.name}</Field>
    <Field label="ID Number:">{content.id_number}</Field>
    <Field label="Course/Year/Section:">{content.course_year_section}</Field>
    <Field label="S.Y.-Semester:">{content.school_year_semester}</Field>
    <Field label="Amount Paid:">{receiptAmount(content.amount)}</Field>
    <Field label="Amount in words:">{content.amount_in_words}</Field>
    <Field label="Status:"><span className="rp-status-badge">{content.status}</span></Field>
    <div className="rp-signature-section">
      {reversal && <ReversedMark reversal={reversal} />}
      <div className="rp-sig-block">
        <div className="rp-sig-label">Received by:</div>
        <div className="rp-sig-area">
          <div className="rp-sig-name">{content.received_by}</div>
          <div className="rp-sig-rule" />
          {signatureUrl && <img className="rp-sig-image" src={signatureUrl} alt="Treasurer signature" />}
        </div>
        <div className="rp-sig-name-label">(Signature over Printed Name)</div>
      </div>
    </div>
  </div>;
}

/** Both copies and the cut line, 620 px wide (the viewer scales it; print and PDF use it unscaled). ``reversal`` is the
 * server's validity answer for the receipt: a reversal marks both copies, null (a valid receipt) adds nothing. */
export default function ReceiptDocument({ content, signatureUrl, reversal = null }: {
  content: ReceiptContent; signatureUrl: string | null; reversal?: Reversal;
}) {
  return <div className="ssg-receipt" lang="en">
    <ReceiptCopy content={content} copy={COPIES[0]} signatureUrl={signatureUrl} reversal={reversal} />
    <div className="receipt-cut-line" aria-hidden="true">
      <span /><span className="rp-cut-label">✂ cut here</span><span />
    </div>
    <ReceiptCopy content={content} copy={COPIES[1]} signatureUrl={signatureUrl} reversal={reversal} />
  </div>;
}
