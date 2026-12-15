import { reportMarkdown, type ResearchResult } from "./api";

// Report download generators. Heavy libraries (jsPDF, docx) are dynamic
// imports so they only load when a download is actually requested, keeping
// the landing bundle fast. This module itself is also lazy-loaded from App.

export function reportSlug(result: ResearchResult): string {
  const slug = result.question
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 60)
    .replace(/-+$/g, "");
  return slug || "report";
}

export function trustScoreOf(result: ResearchResult): number {
  const v = result.verification;
  if (!v || v.claims_checked === 0) return 0;
  const survival = v.supported / v.claims_checked;
  const confs = result.claims
    .map((c) => c.confidence)
    .filter((c): c is number => !!c);
  const avgConf = confs.length
    ? confs.reduce((a, b) => a + b, 0) / confs.length / 100
    : survival;
  return Math.round((0.55 * survival + 0.45 * avgConf) * 100);
}

function saveBlob(blob: Blob, filename: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}

export function downloadMarkdown(result: ResearchResult) {
  saveBlob(
    new Blob([reportMarkdown(result)], { type: "text/markdown" }),
    `quadagent-report-${reportSlug(result)}.md`,
  );
}

// jsPDF's built-in fonts are Latin-1; map common symbols to safe text.
function clean(text: string): string {
  return text
    .replace(/[—–]/g, "-")
    .replace(/·/g, "|")
    .replace(/✗/g, "x")
    .replace(/✓/g, "")
    .replace(/[“”]/g, '"')
    .replace(/[‘’]/g, "'")
    .replace(/₹/g, "Rs. ")
    .replace(/…/g, "...")
    .replace(/[^\x00-\xFF]/g, "");
}

async function logoDataUrl(): Promise<string | null> {
  try {
    const resp = await fetch("/logo.png");
    if (!resp.ok) return null;
    const blob = await resp.blob();
    return await new Promise((resolve) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result as string);
      reader.onerror = () => resolve(null);
      reader.readAsDataURL(blob);
    });
  } catch {
    return null;
  }
}

export async function generatePdf(result: ResearchResult): Promise<Blob> {
  const { jsPDF } = await import("jspdf");
  const doc = new jsPDF({ unit: "pt", format: "a4" });
  const pageW = doc.internal.pageSize.getWidth();
  const pageH = doc.internal.pageSize.getHeight();
  const margin = 52;
  const width = pageW - margin * 2;
  const ink: [number, number, number] = [16, 20, 28];
  const teal: [number, number, number] = [14, 124, 120];
  const muted: [number, number, number] = [70, 82, 102];
  const red: [number, number, number] = [190, 40, 40];
  let y = margin;

  const ensure = (needed: number) => {
    if (y + needed > pageH - margin) {
      doc.addPage();
      y = margin;
    }
  };
  const text = (
    value: string,
    size: number,
    opts: {
      font?: string;
      style?: string;
      color?: [number, number, number];
      x?: number;
      maxWidth?: number;
      lineHeight?: number;
      spaceAfter?: number;
    } = {},
  ) => {
    doc.setFont(opts.font ?? "helvetica", opts.style ?? "normal");
    doc.setFontSize(size);
    doc.setTextColor(...(opts.color ?? ink));
    const lines = doc.splitTextToSize(
      clean(value),
      opts.maxWidth ?? width - ((opts.x ?? margin) - margin),
    ) as string[];
    const lh = opts.lineHeight ?? size * 1.45;
    for (const line of lines) {
      ensure(lh);
      doc.text(line, opts.x ?? margin, y);
      y += lh;
    }
    y += opts.spaceAfter ?? 0;
  };
  const heading = (value: string) => {
    ensure(34);
    y += 14;
    text(value.toUpperCase(), 10, {
      style: "bold",
      color: teal,
      spaceAfter: 6,
    });
    doc.setDrawColor(...teal);
    doc.setLineWidth(1.4);
    doc.line(margin, y - 4, margin + 34, y - 4);
    y += 4;
  };

  // Header: logo + wordmark + teal rule
  const logo = await logoDataUrl();
  if (logo) {
    try {
      doc.addImage(logo, "PNG", margin, y - 6, 40, 40);
    } catch {
      /* logo is decorative; never block the report */
    }
  }
  const brandX = margin + (logo ? 52 : 0);
  doc.setFont("times", "bold");
  doc.setFontSize(22);
  doc.setTextColor(...ink);
  doc.text("Quad", brandX, y + 14);
  const quadW = doc.getTextWidth("Quad");
  doc.setTextColor(...teal);
  doc.text("Agent", brandX + quadW, y + 14);
  doc.setFont("helvetica", "normal");
  doc.setFontSize(8);
  doc.setTextColor(...muted);
  doc.text("SELF-VERIFYING RESEARCH  |  ASK - VERIFY - TRUST", brandX, y + 28);
  y += 48;
  doc.setDrawColor(...teal);
  doc.setLineWidth(2);
  doc.line(margin, y, pageW - margin, y);
  y += 26;

  text("VERIFIED REPORT", 9, { style: "bold", color: teal, spaceAfter: 4 });
  text(result.question, 19, {
    font: "times",
    style: "bold",
    lineHeight: 24,
    spaceAfter: 6,
  });
  const date = new Date().toLocaleDateString("en-IN", {
    day: "numeric",
    month: "long",
    year: "numeric",
  });
  text(`${date}  |  ${result.mode} mode  |  quadagent.vercel.app`, 9, {
    color: muted,
    spaceAfter: 14,
  });

  // Trust score + verification stats box
  const v = result.verification;
  const score = trustScoreOf(result);
  ensure(74);
  doc.setFillColor(244, 248, 247);
  doc.setDrawColor(191, 227, 224);
  doc.roundedRect(margin, y, width, 66, 8, 8, "FD");
  doc.setFont("times", "bold");
  doc.setFontSize(30);
  doc.setTextColor(...teal);
  doc.text(String(score), margin + 18, y + 40);
  doc.setFont("helvetica", "bold");
  doc.setFontSize(7.5);
  doc.setTextColor(...muted);
  doc.text("TRUST SCORE / 100", margin + 18, y + 54);
  const stats: [string, string][] = [
    [String(v.claims_checked), "checked"],
    [String(v.supported), "supported"],
    [String(v.unsupported), "unsupported"],
    [String(v.contradicted), "contradicted"],
    [String(v.dropped), "dropped"],
    [String(v.revision_rounds), v.revision_rounds === 1 ? "revision" : "revisions"],
  ];
  const statX = margin + 118;
  const statW = (width - 118) / stats.length;
  stats.forEach(([num, label], i) => {
    const x = statX + i * statW;
    doc.setFont("times", "bold");
    doc.setFontSize(17);
    doc.setTextColor(...ink);
    doc.text(num, x, y + 34);
    doc.setFont("helvetica", "normal");
    doc.setFontSize(7.5);
    doc.setTextColor(...muted);
    doc.text(label.toUpperCase(), x, y + 50);
  });
  y += 82;

  if (result.summary) {
    heading("Summary");
    text(result.summary, 11, {
      font: "times",
      style: "italic",
      lineHeight: 16,
      spaceAfter: 4,
    });
  }

  const sourceById = new Map(result.sources.map((s) => [s.id, s]));
  heading(`Verified claims (${result.claims.length})`);
  if (!result.claims.length) {
    text("No claims survived verification.", 10.5, { color: muted });
  }
  result.claims.forEach((c, i) => {
    ensure(52);
    text(
      `${i + 1}. ${c.text} [${c.source_id}]` +
        (c.confidence ? `  -  ${c.confidence}% confidence` : ""),
      11,
      { style: "bold", lineHeight: 15, spaceAfter: 3 },
    );
    const quoteStartY = y;
    text(`"${c.quote}"`, 10, {
      font: "times",
      style: "italic",
      color: muted,
      x: margin + 16,
      lineHeight: 14,
      spaceAfter: 2,
    });
    doc.setDrawColor(...teal);
    doc.setLineWidth(1.6);
    doc.line(margin + 6, quoteStartY - 9, margin + 6, y - 12);
    const src = sourceById.get(c.source_id);
    if (src) {
      text(`Source [${src.id}]: ${src.title}`, 8.5, {
        color: muted,
        x: margin + 16,
        spaceAfter: 1,
      });
    }
    if (c.verdict_reason) {
      text(`Critic: ${c.verdict_reason}`, 8.5, {
        color: muted,
        x: margin + 16,
        spaceAfter: 1,
      });
    }
    if (c.panel_votes?.length) {
      text(
        `Panel: ${c.panel_votes.map((p) => `${p.model} - ${p.verdict}`).join("; ")}`,
        8.5,
        { color: muted, x: margin + 16, spaceAfter: 1 },
      );
    }
    y += 10;
  });

  if (result.dropped_claims.length) {
    heading(`Dismissed claims (${result.dropped_claims.length}) - disclosed`);
    result.dropped_claims.forEach((c) => {
      ensure(36);
      text(`x  ${c.text}`, 10.5, { color: red, lineHeight: 14, spaceAfter: 2 });
      if (c.drop_reason || c.verdict_reason) {
        text(c.drop_reason || c.verdict_reason, 8.5, {
          color: muted,
          x: margin + 16,
          spaceAfter: 2,
        });
      }
      y += 6;
    });
  }

  heading(`Sources (${result.sources.length})`);
  result.sources.forEach((s) => {
    ensure(30);
    text(
      `[${s.id}] ${s.title}` +
        (s.quality_score != null
          ? `  -  quality ${s.quality_score}/100${s.quality_label ? ` (${s.quality_label})` : ""}`
          : ""),
      9.5,
      { style: "bold", lineHeight: 13, spaceAfter: 1 },
    );
    if (s.url) {
      text(s.url, 8, { color: teal, x: margin + 16, spaceAfter: 5 });
    }
  });

  if (result.stats) {
    heading("Run stats");
    text(
      `${result.stats.seconds}s  |  ${result.stats.llm_calls} LLM calls  |  ` +
        `${result.stats.searches} searches  |  models: ${result.stats.models_used.join(", ")}`,
      9,
      { color: muted },
    );
  }

  // Footer on every page
  const pages = doc.getNumberOfPages();
  for (let p = 1; p <= pages; p++) {
    doc.setPage(p);
    doc.setFont("helvetica", "normal");
    doc.setFontSize(8);
    doc.setTextColor(...muted);
    doc.text(
      "Generated by QuadAgent - no claim ships unverified.",
      margin,
      pageH - 30,
    );
    doc.text(`Page ${p} of ${pages}`, pageW - margin, pageH - 30, {
      align: "right",
    });
  }

  return doc.output("blob");
}

export async function downloadPdf(result: ResearchResult) {
  saveBlob(
    await generatePdf(result),
    `quadagent-report-${reportSlug(result)}.pdf`,
  );
}

export async function generateDocx(result: ResearchResult): Promise<Blob> {
  const {
    AlignmentType,
    BorderStyle,
    Document,
    ExternalHyperlink,
    HeadingLevel,
    Packer,
    Paragraph,
    ShadingType,
    Table,
    TableCell,
    TableRow,
    TextRun,
    WidthType,
  } = await import("docx");

  const teal = "0E7C78";
  const ink = "10141C";
  const muted = "465266";
  const red = "BE2828";
  const v = result.verification;
  const sourceById = new Map(result.sources.map((s) => [s.id, s]));
  const date = new Date().toLocaleDateString("en-IN", {
    day: "numeric",
    month: "long",
    year: "numeric",
  });

  const run = (
    text: string,
    opts: { bold?: boolean; italic?: boolean; color?: string; size?: number; font?: string } = {},
  ) =>
    new TextRun({
      text,
      bold: opts.bold,
      italics: opts.italic,
      color: opts.color ?? ink,
      size: opts.size ?? 22,
      font: opts.font ?? "Calibri",
    });
  const para = (
    children: InstanceType<typeof TextRun>[],
    opts: { spaceAfter?: number; spaceBefore?: number; indent?: number; borderLeft?: boolean } = {},
  ) =>
    new Paragraph({
      children,
      spacing: { after: opts.spaceAfter ?? 120, before: opts.spaceBefore ?? 0 },
      indent: opts.indent ? { left: opts.indent } : undefined,
      border: opts.borderLeft
        ? { left: { style: BorderStyle.SINGLE, size: 18, color: teal, space: 12 } }
        : undefined,
    });
  const heading = (text: string) =>
    new Paragraph({
      heading: HeadingLevel.HEADING_1,
      spacing: { before: 360, after: 160 },
      children: [run(text.toUpperCase(), { bold: true, color: teal, size: 22 })],
    });

  const statCell = (num: string, label: string) =>
    new TableCell({
      shading: { type: ShadingType.CLEAR, fill: "F4F8F7" },
      children: [
        new Paragraph({
          alignment: AlignmentType.CENTER,
          spacing: { after: 20 },
          children: [run(num, { bold: true, size: 32, font: "Georgia" })],
        }),
        new Paragraph({
          alignment: AlignmentType.CENTER,
          spacing: { after: 60 },
          children: [run(label.toUpperCase(), { color: muted, size: 15 })],
        }),
      ],
    });

  const children: (InstanceType<typeof Paragraph> | InstanceType<typeof Table>)[] = [
    para(
      [run("Quad", { bold: true, size: 44, font: "Georgia" }),
       run("Agent", { bold: true, size: 44, font: "Georgia", color: teal })],
      { spaceAfter: 20 },
    ),
    para([run("SELF-VERIFYING RESEARCH  ·  ASK · VERIFY · TRUST", { color: muted, size: 17 })], {
      spaceAfter: 300,
    }),
    para([run("VERIFIED REPORT", { bold: true, color: teal, size: 19 })], { spaceAfter: 60 }),
    new Paragraph({
      heading: HeadingLevel.TITLE,
      spacing: { after: 120 },
      children: [run(result.question, { bold: true, size: 38, font: "Georgia" })],
    }),
    para(
      [run(`${date}  ·  ${result.mode} mode  ·  quadagent.vercel.app`, { color: muted, size: 19 })],
      { spaceAfter: 240 },
    ),
    new Table({
      width: { size: 100, type: WidthType.PERCENTAGE },
      rows: [
        new TableRow({
          children: [
            statCell(String(trustScoreOf(result)), "trust score / 100"),
            statCell(String(v.claims_checked), "checked"),
            statCell(String(v.supported), "supported"),
            statCell(String(v.unsupported), "unsupported"),
            statCell(String(v.contradicted), "contradicted"),
            statCell(String(v.dropped), "dropped"),
            statCell(String(v.revision_rounds), v.revision_rounds === 1 ? "revision" : "revisions"),
          ],
        }),
      ],
    }),
  ];

  if (result.summary) {
    children.push(heading("Summary"));
    children.push(
      para([run(result.summary, { italic: true, size: 23, font: "Georgia" })], {
        borderLeft: true,
        indent: 200,
      }),
    );
  }

  children.push(heading(`Verified claims (${result.claims.length})`));
  if (!result.claims.length) {
    children.push(para([run("No claims survived verification.", { color: muted })]));
  }
  result.claims.forEach((c, i) => {
    children.push(
      para(
        [run(
          `${i + 1}. ${c.text} [${c.source_id}]` +
            (c.confidence ? `  —  ${c.confidence}% confidence` : ""),
          { bold: true, size: 23 },
        )],
        { spaceBefore: 200, spaceAfter: 80 },
      ),
    );
    children.push(
      para([run(`“${c.quote}”`, { italic: true, color: muted, font: "Georgia" })], {
        borderLeft: true,
        indent: 360,
        spaceAfter: 60,
      }),
    );
    const src = sourceById.get(c.source_id);
    if (src) {
      children.push(
        para([run(`Source [${src.id}]: ${src.title}`, { color: muted, size: 19 })], {
          indent: 360,
          spaceAfter: 40,
        }),
      );
    }
    if (c.verdict_reason) {
      children.push(
        para([run(`Critic: ${c.verdict_reason}`, { color: muted, size: 19 })], {
          indent: 360,
          spaceAfter: 40,
        }),
      );
    }
    if (c.panel_votes?.length) {
      children.push(
        para(
          [run(
            `Panel: ${c.panel_votes.map((p) => `${p.model} — ${p.verdict}`).join("; ")}`,
            { color: muted, size: 19 },
          )],
          { indent: 360, spaceAfter: 40 },
        ),
      );
    }
  });

  if (result.dropped_claims.length) {
    children.push(heading(`Dismissed claims (${result.dropped_claims.length}) — disclosed`));
    result.dropped_claims.forEach((c) => {
      children.push(
        para([run(`✗  ${c.text}`, { color: red, size: 22 })], { spaceBefore: 120, spaceAfter: 40 }),
      );
      if (c.drop_reason || c.verdict_reason) {
        children.push(
          para([run(c.drop_reason || c.verdict_reason, { color: muted, size: 19 })], {
            indent: 360,
            spaceAfter: 40,
          }),
        );
      }
    });
  }

  children.push(heading(`Sources (${result.sources.length})`));
  result.sources.forEach((s) => {
    children.push(
      para(
        [run(
          `[${s.id}] ${s.title}` +
            (s.quality_score != null
              ? `  —  quality ${s.quality_score}/100${s.quality_label ? ` (${s.quality_label})` : ""}`
              : ""),
          { bold: true, size: 20 },
        )],
        { spaceBefore: 120, spaceAfter: 30 },
      ),
    );
    if (s.url) {
      children.push(
        new Paragraph({
          indent: { left: 360 },
          spacing: { after: 60 },
          children: [
            new ExternalHyperlink({
              link: s.url,
              children: [run(s.url, { color: teal, size: 18 })],
            }),
          ],
        }),
      );
    }
  });

  if (result.stats) {
    children.push(heading("Run stats"));
    children.push(
      para([
        run(
          `${result.stats.seconds}s  ·  ${result.stats.llm_calls} LLM calls  ·  ` +
            `${result.stats.searches} searches  ·  models: ${result.stats.models_used.join(", ")}`,
          { color: muted, size: 19 },
        ),
      ]),
    );
  }

  children.push(
    para([run("Generated by QuadAgent — no claim ships unverified.", { italic: true, color: muted, size: 19 })], {
      spaceBefore: 480,
    }),
  );

  const doc = new Document({
    creator: "QuadAgent",
    title: `QuadAgent Verified Report — ${result.question}`,
    sections: [{ children }],
  });
  return Packer.toBlob(doc);
}

export async function downloadDocx(result: ResearchResult) {
  saveBlob(
    await generateDocx(result),
    `quadagent-report-${reportSlug(result)}.docx`,
  );
}
