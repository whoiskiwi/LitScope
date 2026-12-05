---
title: LitScope API
emoji: 📚
colorFrom: blue
colorTo: indigo
sdk: docker
pinned: false
app_port: 7860
---

# LitScope Backend API

FastAPI backend for LitScope — IS Literature Explorer.

Semantic search over 10,031 papers from the AIS Senior Scholars' Basket of 8
(MISQ, ISR, JMIS, EJIS, ISJ, JAIS, JIT, JSIS), using `whoiskiwi/bge-large-is-finetuned`
embeddings (bge-large-en-v1.5 fine-tuned on IS query→paper pairs).

- `GET /api/search?q=...` — optional `journals=MISQ,EJIS`, `year_min`, `year_max`, `only_behavioral`, `top_k`, `offset`
- `GET /api/stats` — corpus statistics
- `GET /api/health` — readiness

**Frontend:** deployed on Vercel. Source: https://github.com/whoiskiwi/LitScope
