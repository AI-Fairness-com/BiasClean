# ⚖️ BiasClean™ Legal & Ethical Disclaimer

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-green.svg)](https://www.apache.org/licenses/LICENSE-2.0)

This disclaimer outlines the limitations of the **BiasClean Toolkit** when used for bias mitigation in datasets across regulated UK domains.  
It ensures clarity for users in sensitive sectors such as **Justice**, **Healthcare**, and **Finance**.

---

## 📌 1. General Disclaimer

The **BiasClean Toolkit is a research and educational tool for bias mitigation.**  
It is **not** a regulatory-approved auditing system, compliance tool, or certified fairness instrument.

**BiasClean:**
- Does **not** provide legal, medical, financial, or regulatory compliance guarantees
- Does **not** certify datasets as "fair" or "compliant" for regulatory purposes
- Must **not** be used as the sole basis for declaring bias-free datasets
- Should be used **only** with appropriate domain expertise and validation

All outputs are informational and intended for bias exploration, research, and educational purposes.

---

## 📌 2. Dataset Requirements & GDPR

**Users are responsible for ensuring that:**
- All uploaded datasets are **fully anonymised** and comply with data protection laws
- No personal identifiers are included (names, addresses, NHS numbers, etc.)
- They comply with:
  - **UK GDPR**
  - **Data Protection Act 2018**
  - **Equality Act 2010**
  - Domain-specific regulatory requirements
  - Organizational data governance policies

BiasClean does **not** keep personal data: the web server deletes an uploaded file as soon as it has been read, and each result file once it has been downloaded, or 60 minutes after the run if it is not. Run locally, BiasClean writes its results only to the user's own `biasclean_results/` folder. BiasClean cannot accept liability for datasets uploaded by users.

---

## ⚖️ 3. Justice Domain Disclaimer

**The BiasClean Justice Domain:**
- Is **not** a certified risk assessment or auditing tool
- Does **not** provide legal compliance guarantees under:
  - **Ministry of Justice guidelines**
  - **Equality Act 2010 protections**
  - **Human Rights Act 1998**
- Has **not** been evaluated or approved by UK regulatory bodies
- Must **not** be used for operational justice decisions, sentencing, or parole assessments

**COMPAS validation results (composite bias score 0.0797 to 0.0303 in v3.11.12) demonstrate statistical improvements in the weighted data only** and do not constitute legal compliance.

---

## 🏥 4. Healthcare Domain Disclaimer

**The BiasClean Health Domain:**
- Is **not a medical device** or clinical tool
- Does **not** provide NHS compliance or clinical safety guarantees
- Must not be used for:
  - Patient diagnosis or treatment decisions
  - Clinical risk assessments
  - NHS commissioning or resource allocation
  - Medical research without ethical approval

**Health domain weights are research-based** and require clinical validation for real-world use.

---

## 💳 5. Finance Domain Disclaimer

**The BiasClean Finance Domain:**
- Is **not** FCA-approved or regulated
- Does **not** provide compliance guarantees for:
  - **Consumer Duty requirements**
  - **Fair lending regulations**
  - **Financial promotions**
  - **Anti-money laundering checks**
- Must not be used in regulated financial decision-making

**Finance fairness outputs are for research purposes only.**

---

## 🎓 6. Education Domain Disclaimer

**The BiasClean Education Domain:**
- Does **not** replace institutional equality assessments
- Must not be used for:
  - Admission decisions
  - Student grading or progression
  - Ofsted compliance reporting
  - Educational resource allocation

Education bias mitigation requires expert pedagogical review.

---

## 💼 7. Hiring & Business Domain Disclaimer

**The BiasClean Hiring Domain:**
- Is **not** EHRC-approved or certified
- Does **not** guarantee Equality Act compliance
- Must not be used for:
  - Recruitment decisions
  - Promotion assessments
  - Pay gap reporting without expert validation
  - Diversity monitoring without HR oversight

**Workplace bias mitigation requires professional HR consultation.**

---

## 🏛️ 8. Governance Domain Disclaimer

**The BiasClean Governance Domain:**
- Does not provide public sector compliance certification
- Must not be used for:
  - Resource allocation decisions
  - Policy development without expert review
  - Public service eligibility determinations
  - Government reporting without validation

---

## 🔍 9. Limitations of Bias Mitigation

**While BiasClean demonstrates statistical improvements:**
- The COMPAS result (composite bias score 0.0797 to 0.0303) is a research result, not a compliance guarantee
- BiasClean equalises groups' outcome rates in the weighted data, not in a model's predictions: a model trained on its output must have its own predictions checked
- BiasClean adds one weight per row and creates no synthetic rows; heavy weighting can reduce the effective sample size
- Statistical significance ≠ practical impact or legal defensibility
- Domain weights are evidence-based but require contextual adaptation
- Bias mitigation requires **domain expertise**, **legal review**, and **stakeholder consultation**

BiasClean is not responsible for misinterpretation or misuse of mitigated datasets.

---

## ⚠️ 10. UK Regulatory Context

**Specific UK Considerations:**
- **Justice**: Not evaluated by Ministry of Justice or HM Inspectorate
- **Health**: Not reviewed by NHS Digital or MHRA
- **Finance**: Not approved by FCA or Bank of England
- **Education**: Not endorsed by Department for Education
- **Hiring**: Not certified by Equality and Human Rights Commission

**Users must seek independent legal advice** for compliance with UK regulations.

---

## 🛡️ 11. Liability & User Responsibility

**BiasClean and its contributors:**
- Provide the toolkit **"as is"** under Apache-2.0
- Offer no warranties of accuracy, suitability, or compliance
- Accept no liability for:
  - Decisions made using bias-mitigated datasets
  - Regulatory non-compliance
  - Any damages resulting from use or misuse
  - Legal challenges arising from dataset usage

**Users assume full responsibility for:**
- Appropriate dataset preparation and validation
- Domain-compliant use of mitigated datasets
- Independent legal and regulatory review
- Consulting qualified professionals when required

---

## 📬 Contact

For academic enquiries, documentation questions, or domain-specific clarification:  
`info@ai-fairness.com`

---

*Last updated: December 2026*  
*BiasClean Toolkit v3.11.13*
