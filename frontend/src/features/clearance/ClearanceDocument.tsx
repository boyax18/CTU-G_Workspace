/** WF-06 CL-03 DEPARTMENTAL CLEARANCE (WF-06.05): two identical stacked copies of one clearance record.
 *
 * Both copies render the same server document (``getClearanceDocument``): the subject table (Code, Title/Description,
 * Instructor name, Signature; at least ``minimum_rows`` rows, more rows extend both copies) and the six signatory
 * blocks (left: Organization Treasurer, Computer Lab In-charge, Class Adviser; right: Student's signature,
 * Organization Adviser, Department Chairperson). A line shows a signature image only for an approval the server
 * recorded (``signoff_id``): the exact signature version bound to that approval, fetched privately. Names are the
 * historical signer recorded with the approval, so later reassignments never rewrite a completed document. */
import type { ReactNode } from 'react';
import ctuLogo from '../../assets/clearance/ctu-logo.png';
import bagongPilipinasLogo from '../../assets/clearance/bagong-pilipinas-logo.png';
import rankings from '../../assets/clearance/university-rankings.png';
import type { ClearanceDocumentData, DocumentLine } from './clearanceApi.ts';

export type SignatureUrls = Readonly<Record<number, string>>;

function Line({ children }: { children: ReactNode }) {
  return <span className="cl-line">{' '}{children}{' '}</span>;
}

function SignatoryBlock({ line, urls }: { line: DocumentLine; urls: SignatureUrls }) {
  const url = line.signoff_id ? urls[line.signoff_id] : undefined;
  return <div className="cl-sig-block">
    <div className="cl-sig-line">
      {url && <img className="cl-sig-inline" src={url} alt={`Signature of ${line.name ?? 'the signatory'}`} />}
      {line.name ? <div className="cl-sig-person">{line.name}</div> : <div className="cl-sig-blank" />}
    </div>
    <div className="cl-sig-role">{line.role}</div>
  </div>;
}

function Copy({ data, urls }: { data: ClearanceDocumentData; urls: SignatureUrls }) {
  const blanks = Math.max(0, data.minimum_rows - data.subjects.length);
  return <section className="cl-copy">
    <div className="cl-hdr">
      <img className="cl-hdr-logo" src={ctuLogo} alt="Cebu Technological University logo" />
      <div className="cl-hdr-text">
        <div className="cl-hdr-rep">Republic of the Philippines</div>
        <div className="cl-hdr-uni">CEBU TECHNOLOGICAL UNIVERSITY</div>
        <div className="cl-hdr-camp">{data.campus}</div>
      </div>
      <img className="cl-hdr-logo" src={bagongPilipinasLogo} alt="Bagong Pilipinas logo" />
    </div>
    <div className="cl-title">{data.title}</div>
    <div className="cl-sem"><Line>{data.term}</Line> Sem, AY <Line>{data.academic_year}</Line></div>
    <table className="cl-info">
      <tbody>
        <tr>
          <td><Line>{data.student.name}</Line></td>
          <td><Line>{data.student.course_year_section}</Line></td>
          <td><Line>{data.student.id_number}</Line></td>
        </tr>
        <tr className="cl-cap"><td>(Name of Student)</td><td>(Course, Year &amp; Section)</td><td>ID Number</td></tr>
      </tbody>
    </table>
    <table className="cl-subjects">
      <colgroup>
        <col className="cl-col-code" /><col className="cl-col-title" /><col className="cl-col-name" /><col className="cl-col-sig" />
      </colgroup>
      <thead>
        <tr><th colSpan={2}>Subjects</th><th colSpan={2}>Instructors/Professors</th></tr>
        <tr><th>Code</th><th>Title/Description</th><th>Name</th><th>Signature</th></tr>
      </thead>
      <tbody>
        {data.subjects.map((row) => {
          const url = row.signoff_id ? urls[row.signoff_id] : undefined;
          return <tr key={row.requirement_id}>
            <td>{row.code}</td>
            <td>{row.title}</td>
            <td>{row.name ?? ''}</td>
            <td className="cl-sig-cell">{url && <img className="cl-sig-img" src={url} alt={`Signature of ${row.name ?? 'the instructor'}`} />}</td>
          </tr>;
        })}
        {Array.from({ length: blanks }, (_, index) => <tr key={`blank-${index}`}><td>{' '}</td><td /><td /><td /></tr>)}
      </tbody>
    </table>
    <div className="cl-sigs">
      <div className="cl-sig-col cl-sig-col-left">
        {data.left.map((line) => <SignatoryBlock key={line.role} line={line} urls={urls} />)}
      </div>
      <div className="cl-sig-col cl-sig-col-right">
        {data.right.map((line) => <SignatoryBlock key={line.role} line={line} urls={urls} />)}
      </div>
    </div>
  </section>;
}

/** The whole sheet (210 mm wide): first copy, the STUDENT'S COPY divider, the second copy and the rankings footer. */
export default function ClearanceDocument({ data, urls }: { data: ClearanceDocumentData; urls: SignatureUrls }) {
  return <div className="ctug-clearance" lang="en">
    <Copy data={data} urls={urls} />
    <div className="cl-divider">— — — — — — — — STUDENT&apos;S COPY — — — — — — — —</div>
    <Copy data={data} urls={urls} />
    <div className="cl-rankings"><img src={rankings} alt="University rankings" /></div>
  </div>;
}
