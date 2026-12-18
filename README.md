<!-- © 2026 P. Procyk. All rights reserved.
Proprietary and confidential intellectual property of P. Procyk.
Unauthorized copying or distribution of this file, via any medium, is strictly prohibited. -->

<div align="center">
  <img src="brand_assets/talos-source.png" alt="TALOS — Bronze Guardian" width="300">

  <h1>TALOS</h1>
  <strong>The Eternal Curator · Le conservateur éternel</strong>

  Local-first knowledge preservation / Préservation locale des connaissances

  <img src="carbon_ui/materials/ci-header.png" alt="Cognitive Industries — Les Industries Cognitives" width="220">

  **Windows · CARBON · EN / FR · Private pre-beta**

  [User guide](USER_GUIDE.md#english) · [Guide français](USER_GUIDE.md#français) · [Security](SECURITY.md) · [Contact](mailto:p.procyk.media@gmail.com)
</div>

---

## Preserve your knowledge. Retain ownership.

TALOS is a Windows desktop utility for preserving accessible ChatGPT conversations and associated recoverable resources in a local archive. It keeps collection separate from knowledge exploration and management. Its intended companion, SOVEREIGN KEEP, is a separate system under development.

### What TALOS does

| Capability | Purpose |
| :--- | :--- |
| Full library | Index accessible conversations and save new or changed records |
| Recent sessions | Select a count from 1 to 10,000 (default 250) |
| Single conversation | Preserve one selected conversation |
| Local repair | Reconstruct readable transcripts from existing JSON |
| Archive verification | Inspect the consistency of saved records and available files |
| Reference inventory | Index project, GPT, plugin and skill references |
| File selection | Choose among 19 file-type categories |
| Execution control | Pause, resume and stop at safe checkpoints |
| Daily backup | Configure the existing Windows scheduled operation |

The CARBON interface offers English and Canadian French, light and dark appearances, retractable navigation, progress feedback and support diagnostics. The native interface remains available as a fallback.

## Get started

This is a **private source-based pre-beta**, not a public installer or an open-source release.

1. Obtain an authorized copy of this repository in a writable local directory.
2. Use Windows with Python 3.12 (the qualified environment).
3. Install the listed dependencies in a dedicated Python environment:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
4. Launch CARBON:
   ```powershell
   .\.venv\Scripts\python.exe talos_carbon.py
   ```
   Alternatively, with the correct Python environment active, run `START_TALOS_CARBON.cmd`. Use `START_BACKUP.cmd` for the native fallback.
5. Read the [user guide](USER_GUIDE.md) before collecting data. Begin with a small authorized test and verify the resulting archive.

## Your archive stays local

The application stores records under `chatgpt_full_archive/` in its own directory. The archive may contain raw conversation JSON, Markdown transcripts, binary files, reference inventories and diagnostics. These records and local credentials are deliberately excluded from version control.

Available source files can be retained offline; missing, deleted or inaccessible resources are not guaranteed recoverable. References are not evidence that binary files were downloaded. Online operation depends on source availability, applicable permissions and service terms. TALOS is independent software, not an official OpenAI product.

## Qualification and release status

The development environment previously passed 59 offline regression tests and 40 frontend layout cases (five views, two sizes, two languages and two themes). Those tests are not proof of unrestricted source recovery or public distribution readiness. Fresh-machine installation, final visual approval, shutdown stability and companion integration remain release gates.

## Français

TALOS est un utilitaire Windows de sauvegarde locale des conversations et des ressources récupérables. Il permet la sauvegarde complète, récente ou individuelle, la sélection des fichiers, la réparation et la vérification hors ligne ainsi que la planification quotidienne. L'interface CARBON est bilingue et propose deux thèmes.

Consultez le [guide d'utilisation en français](USER_GUIDE.md#français) pour l'installation, l'exploitation et le dépannage.

---

<div align="center">
  <img src="carbon_ui/materials/ci-header.png" alt="Les Industries Cognitives" width="240">

  **Cognitive Industries / Les Industries Cognitives**

  Pierre-Edward Procyk

  [p.procyk.media@gmail.com](mailto:p.procyk.media@gmail.com) · [LinkedIn](https://www.linkedin.com/in/pierre-edward-procyk-223b75305)

  © 2026 P. Procyk. All rights reserved. / Tous droits réservés.

  Proprietary software · [License](LICENSE)
</div>
