# Sample dataset: Brightpath Cloud (fictional)

**Everything in this folder is fictional.** Brightpath Cloud is a made-up B2B SaaS company and
"Example Retail Co." is a made-up customer. The documents exist only to demonstrate the AI Security
Questionnaire Assistant end to end. They are not real policies, the SOC 2 excerpt is not a real
SOC 2 report and was not issued by any audit firm, and the ISO 27001 material does not describe a
real certificate. No real people, employers or personal data appear here.

| Folder | Upload as | Contents |
| --- | --- | --- |
| `policies/` | `policy` | 12 company policies and standards (markdown) |
| `soc2/` | `soc2_report` | Fictional excerpt in the shape of a SOC 2 Type II report (system description and selected controls) |
| `iso27001/` | `iso27001` | Fictional ISMS scope statement and Statement of Applicability excerpt |
| `questionnaires/` | questionnaire | The same 30-question customer questionnaire as CSV, XLSX and JSON |

Some questions are deliberately **not** covered by the documents (for example FedRAMP, bring-your-own-key
and a bug bounty program) so you can see how the assistant reports insufficient evidence instead of
guessing.

Load everything with:

```bash
cd api && python -m app.cli load-sample --generate
```
