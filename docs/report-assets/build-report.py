#!/usr/bin/env python3
"""Build the report with local Pandoc + XeLaTeX, without Docker or services.
Usage from any directory: python3 docs/report-assets/build-report.py
All fonts and layout assets are bundled beside this script; no network needed.
"""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "docs/report-assets"
REPORT = ROOT / "docs/04-REPORT.md"
OUTPUT = ROOT / "docs/04-REPORT.pdf"

CARD = r"""
\thispagestyle{plain}
\begingroup
\setlength{\fboxsep}{16pt}
\setlength{\fboxrule}{0.6pt}
\noindent\fcolorbox{rule}{card}{%
\begin{minipage}[c][48mm][s]{\dimexpr\linewidth-34pt\relax}
{\fontsize{26}{29}\selectfont\bfseries\color{black}FraudLoop}\hfill{\scriptsize\ttfamily\color{accent}CSE 816}\par
{\bfseries\color{ink}Final Report · Capstone Project}\par
\vfill
{\color{rule}\hrule}\vspace{10pt}
\begin{minipage}[t]{.47\linewidth}
{\scriptsize\ttfamily\color{muted}TEAM}\par
{\small\bfseries ChaasBetterThanLassi}\par\vspace{6pt}
{\scriptsize\ttfamily\color{muted}AUTHORS}\par
{\small Kaushalraj Puwar \texttt{(IMT2023063)}\\Harsh Gupta \texttt{(IMT2023121)}}
\end{minipage}\hfill
\begin{minipage}[t]{.48\linewidth}
{\scriptsize\ttfamily\color{muted}COURSE}\par
{\small CSE 816 Software Production Engineering}\par\vspace{6pt}
{\scriptsize\ttfamily\color{muted}REPOSITORY}\par
{\scriptsize\href{https://github.com/KaushalrajPuwar/fraudloop}{https://github.com/KaushalrajPuwar/fraudloop}}
\end{minipage}
\end{minipage}}
\endgroup
\vspace{9pt}
"""

def main():
    for tool in ("pandoc", "xelatex"):
        if not shutil.which(tool):
            raise SystemExit(f"Requires local {tool} on PATH.")
    text = REPORT.read_text()
    # Raw HTML keeps the identity card readable in Markdown. The PDF equivalent
    # carries exactly the same author/course/repository metadata.
    text = re.sub(r"<header class=\"header-card\">.*?</header>", "", text, count=1, flags=re.S)
    text = text.replace("\n---\n", "\n")
    body = subprocess.check_output(["pandoc", "--from=markdown", "--shift-heading-level-by=-1", "--to=latex", "--wrap=none", "--resource-path=docs"], input=text, text=True, cwd=ROOT)
    body = body.replace(r"\begin{verbatim}", r"\begin{ReportCode}" + "\n" + r"\begin{verbatim}")
    body = body.replace(r"\end{verbatim}", r"\end{verbatim}" + "\n" + r"\end{ReportCode}")
    body = body.replace("{images/", "{docs/images/")
    body = body.replace(r"\includegraphics[", r"\includegraphics[height=47mm,keepaspectratio,")
    # Six page groups, with the long extension and implementation sharing a page.
    for title in ("2. Architecture", "3. Tool choices", "4. The cutting-edge extension", "6. Challenges", "7. Evaluation against the rubric"):
        body = body.replace(r"\section{" + title + "}", r"\clearpage" + "\n" + r"\section{" + title + "}")
    with tempfile.TemporaryDirectory(prefix="fraudloop-report-") as tmp:
        source = Path(tmp) / "report.tex"
        # Pandoc supplies its compatibility macros and table/image dependencies.
        shell = subprocess.check_output(["pandoc", "--from=markdown", "--shift-heading-level-by=-1", "--to=latex", "--standalone", "--include-in-header=" + str(ASSETS / "report-header.tex"), "-V", "geometry:margin=18mm,top=17mm,bottom=18mm,headheight=14pt", "-V", "papersize:a4", "-V", "fontsize:10pt", "-V", "mainfont:Arimo-Regular.ttf", "-V", f"mainfontoptions:Path={ASSETS}/,BoldFont=Arimo-Bold.ttf,ItalicFont=Arimo-Regular.ttf", "-V", "monofont:RobotoMono-Regular.ttf", "-V", f"monofontoptions:Path={ASSETS}/,BoldFont=RobotoMono-Bold.ttf", "-V", "colorlinks:true"], input=text, text=True, cwd=ROOT)
        preamble = shell.split(r"\begin{document}")[0]
        source.write_text(preamble + r"\begin{document}" + "\n" + CARD + "\n" + body + "\n" + r"\end{document}")
        for _ in range(2):
            run = subprocess.run(["xelatex", "-interaction=nonstopmode", "-halt-on-error", f"-output-directory={tmp}", str(source)], cwd=ROOT, text=True, capture_output=True, timeout=90)
            if run.returncode:
                raise SystemExit(run.stdout[-6000:] + run.stderr)
        log = (Path(tmp) / "report.log").read_text()
        for warning in log.splitlines():
            if "Overfull" in warning or "Missing character" in warning:
                print(warning)
        result = Path(tmp) / "report.pdf"
        if not result.read_bytes().startswith(b"%PDF-"):
            raise SystemExit("Invalid PDF signature")
        shutil.copyfile(result, OUTPUT)
    print(f"Built {OUTPUT.relative_to(ROOT)} ({OUTPUT.stat().st_size:,} bytes)")

if __name__ == "__main__":
    main()
