# Byrne 417 impulse campaign (2026 Q4) — ops pointer

Bulk raw CSVs and the MS/analysis plan now live in sibling repos. This folder keeps a short pointer so Feature 3 work remains discoverable from the ops tree.

| Resource | Repo |
|----------|------|
| **Raw data + checksums** | [`elandahl/plant-sensor-data`](https://github.com/elandahl/plant-sensor-data) → `byrne417/impulse-staircase-2026q4/` |
| **Analysis plan, thesis outline, scripts** | [`elandahl/plant-sensor-byrne-integrity`](https://github.com/elandahl/plant-sensor-byrne-integrity) |
| **Lab firmware (staircase)** | [`lab/byrne417_10/`](../byrne417_10/) in this repo |

## Rollback

Before the split, full CSVs were in this tree. Restore with:

```bash
git checkout pre-byrne-campaign-split -- lab/byrne417-impulse-campaign-2026q4/
```

Tag: `pre-byrne-campaign-split` → commit `5789fdb`.
