# Demo script (about five minutes)

Start a demo as the [local demo runbook](../deployment/LOCAL_DEMO_RUNBOOK.md) describes, then sign in with an officer account from `demo-logins.json`. The screenshots use development photos, which were also used to fix the extractor. Results on other packages are usually worse.

## 1. Capture

Choose **New Inspection** and add one photo of each printed panel.

![New inspection with package photographs selected](../images/demo/1-new-inspection.png)

## 2. Evidence

Choose **Create inspection and extract**. The dossier shows the photos with boxes on the text that was read.

![Dossier with OCR evidence on the package photograph](../images/demo/2-evidence.png)

## 3. Check the values

Say this out loud: every value is unconfirmed until the officer checks it. On this pack the product name is the brand, and the net quantity was not read. Correct them with **Edit**; the original reading is kept.

![Declaration review with extracted values](../images/demo/3-declarations.png)

## 4. Assess

Choose **Assess Compliance**. Each rule reads *detected*, *not detected in these photos* or *officer must verify*. The result is always inconclusive, and the ruleset is provisional.

![System assessment with per-rule status](../images/demo/4-assessment.png)

Then record your own decision, lock the dossier and use **Export Report**.

## 5. When a photo cannot be read

The other photos are kept and the unread one is named. This example also shows a wrong manufacturer value, which is why the officer checks each one.

![Warning that one photograph could not be read](../images/demo/5-unread-photo.png)
