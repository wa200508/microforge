# What our models contain, and what structural compression could change

**Audit date: December 26, 2026.** This review combines read-only inspection of our local GGUF files, the runtime-reported llama.cpp source revision, upstream configurations, and primary research. It proposes experiments; it reports no new compression or training results. The running campaign and its frozen checkout were left unchanged.

The central finding is that MicroForge has mostly investigated **how to use a fixed model**. Its agent populations, source briefing, typed edits, reviewers, and token allowances change the surrounding computation. They do not replace the model's learned matrices with a smaller representation. That is a different, directly relevant research direction for the objective of preserving useful performance in a smaller deployment.

There are substantial structures to target: roughly two-thirds of the smaller Qwen models' parameters, and three-quarters of the 32B model's parameters, are in feed-forward matrices. Attention also maintains a large context-dependent cache. Gemma E4B has an additional, exceptionally large per-layer embedding table. Each calls for different compression methods and different success criteria.

## Evidence and scope

The reproducible observations are [local-model-structure.json](../model_structure/local-model-structure.json) and [serving-audit.json](../model_structure/serving-audit.json). The first records metadata, stored parameter totals, matrix groups, quantization types, and representative tensor shapes. The second records the server identity, campaign checkpoint identities, upstream configuration revisions, and inspected source hashes. [inspect_gguf.py](../model_structure/inspect_gguf.py) reads directories and metadata without loading tensor payloads or invoking inference. Use `--full-index` for every tensor rather than the compact representative index committed here.

The three Qwen weight SHA-256 values are the existing campaign's validated freeze values. This audit freshly fingerprints their GGUF directories; it does not claim to have reread every weight byte. Parameter accounting sums stored tensor elements, including any serialized buffers; it does not certify a trainable or active-parameter count. Header inspection identifies the layout and stored format, not the accuracy of quantization or the complete conversion history. Upstream configurations provide a cross-check, rather than replacing direct inspection of our artifacts.

The **current campaign** uses Qwen3 4B, 8B, and 32B. The **earlier deployment** also served Mistral-7B-Instruct-v0.3 and Gemma-4-E4B-it. The Gemma multimodal sidecar is inspected separately. Historical Qwen2.5, Qwen3.5, and Phi experiments in the repository are not additional models loaded by this campaign.

## How a request reaches the neural network

The directory name of the deployment stack contains `ollama`, but its running service is **llama.cpp**, not the Ollama server. Docker maps host port 11434 to the llama.cpp router on container port 8080. The binary reports **1.2.0-dev, build 13449, commit `0e66caddc`**; the observed image identity is recorded in the audit JSON.

1. MicroForge sends an OpenAI-compatible `/v1/chat/completions` request containing the model alias, messages, sampling controls, and optional tool or JSON schema definitions. The campaign client is pinned at [study.py, commit 2fbbdf6](https://github.com/wa200508/microforge/blob/2fbbdf6491f0d46d45c7f6af4775efab6aae2de2/research/final_campaign/study.py).
2. The router resolves the alias through a model preset and forwards the request to that model instance. `--models-max 1` means at most one resident model, not an expert selected inside a mixture-of-experts network. See the pinned [server router documentation](https://github.com/ggml-org/llama.cpp/blob/0e66caddc/tools/server/README.md#router-mode).
3. The GGUF loader reads hyperparameters and named tensors. The model factory selects an implementation using the architecture tag. Our Qwen files select `qwen3`; Mistral selects the `llama` implementation; Gemma selects `gemma4`. See [model loader](https://github.com/ggml-org/llama.cpp/blob/0e66caddc/src/llama-model-loader.cpp) and [architecture factory](https://github.com/ggml-org/llama.cpp/blob/0e66caddc/src/llama-model.cpp).
4. That implementation builds the computation graph: embeddings, attention, feed-forward transformations, normalization, residual additions, and vocabulary logits. Weight placement and supported kernels determine which operations run on CPU or GPU.

The campaign configures one slot and 32,768 context tokens. It requests full offload for 4B/8B and 28 GPU layers for 32B. Thus latency also reflects a CPU/GPU placement difference. `--reasoning-format deepseek` configures response parsing; it does **not** turn Qwen into DeepSeek's latent-attention architecture. The 1,536-token thinking allowance and tool/schema constraints likewise do not alter learned tensor dimensions. The temporary CUDA fusion compatibility switch changes execution, not model size. [Deployment configuration source](https://github.com/wa200508/microforge/blob/2fbbdf6491f0d46d45c7f6af4775efab6aae2de2/research/final_campaign/operations.py).

## The Qwen structures we actually have

These are **dense, decoder-only Transformers**. There are no expert banks or learned expert routers in these three files. Research about pruning experts from Qwen3-30B-A3B concerns a different architecture.

| Inspected property | Qwen3 4B | Qwen3 8B | Qwen3 32B |
| --- | ---: | ---: | ---: |
| Stored scalar parameters | 4,022,468,096 | 8,190,735,360 | 32,762,123,264 |
| Decoder blocks | 36 | 36 | 64 |
| Residual width `d` | 2,560 | 4,096 | 5,120 |
| Feed-forward width `m` | 9,728 | 12,288 | 25,600 |
| Query heads / KV heads | 32 / 8 | 32 / 8 | 64 / 8 |
| Dimension of each attention head | 128 | 128 | 128 |
| Query projection output width | 4,096 | 4,096 | 8,192 |
| Stored vocabulary rows | 151,936 | 151,936 | 151,936 |
| Input embedding / output head tied | Yes | No | No |
| MLP matrix parameters / total | 66.86% | 66.37% | 76.81% |
| Attention matrix parameters / total | 23.46% | 18.43% | 18.44% |
| Embedding plus separate output parameters / total | 9.67% | 15.20% | 4.75% |
| GGUF file size, decimal GB | 2.497 | 5.028 | 19.762 |

These values come from the inspected tensor directories. Their structure agrees with the pinned [4B configuration](https://huggingface.co/Qwen/Qwen3-4B/blob/1cfa9a7208912126459214e8b04321603b3df60c/config.json), [8B configuration](https://huggingface.co/Qwen/Qwen3-8B/blob/b968826d9c46dd6066d109eabc6255188de91218/config.json), and [32B configuration](https://huggingface.co/Qwen/Qwen3-32B/blob/9216db5781bf21249d130ec9da846c4624c16137/config.json). In particular, both smaller models have **36** blocks. Query width is not always the residual width, so inferring a head dimension by dividing residual width by head count would be wrong here. Configurations disable sliding-window attention. The files declare a 40,960-token native context length; the deployed context is 32,768. Neither should be replaced with a family-level extended-context marketing limit.

A block first normalizes its input, projects queries, keys, and values, normalizes Q and K within each head, applies rotary position encoding, and performs grouped-query causal attention. A residual addition is followed by another normalization and a gated feed-forward transformation. The final block output is normalized and projected to vocabulary logits. The Qwen3 report describes GQA, SwiGLU, RoPE, RMSNorm, and the added QK normalization. [Qwen3 technical report, architecture](https://arxiv.org/html/2505.09388v1#S2).

```mermaid
flowchart LR
  T[Token IDs] --> E[Embedding table]
  E --> A[RMSNorm, Q/K/V projections, QK norm, RoPE, GQA]
  A --> R[Residual addition]
  R --> F[RMSNorm and gated MLP]
  F --> S[Residual addition]
  S --> N[Repeat 36 or 64 blocks]
  N --> H[Final RMSNorm and vocabulary projection]
```

The diagram abbreviates the residual bypasses. Algebraically, with token representations treated as column vectors:

`a = x + Attention(RMSNorm(x))`

`y = a + W_down [SiLU(W_gate RMSNorm(a)) ⊙ (W_up RMSNorm(a))]`

Attention includes QK normalization and RoPE in the order shown by the pinned implementation. This equation identifies **three distinct MLP matrices**, not one compressible black box. Learned normalization gains and residual paths must also remain consistent after a transformation. [Executed Qwen graph and tensor declarations](https://github.com/ggml-org/llama.cpp/blob/0e66caddc/src/models/qwen3.cpp).

For 8B, one block stores `W_gate` and `W_up` as 12,288 × 4,096 logical matrices, and `W_down` as 4,096 × 12,288. Q and output projections are 4,096 × 4,096; K and V are 1,024 × 4,096. The committed inspector reverses GGUF's storage dimensions to report these conventional output-by-input shapes. The 4B output projection from attention is 2,560 × 4,096; the 32B one is 5,120 × 8,192. A compressor must preserve those interfaces explicitly.

## Compression already present

The three Qwen GGUFs contain **Q4_K, Q6_K, and F32 tensors**. `Q4_K_M` is a mixed quantization recipe, not a claim that every stored scalar occupies exactly four bits. Their complete files occupy approximately **4.97, 4.91, and 4.83 bits per stored parameter**, respectively, including metadata and padding. The inspected 4B embedding table is Q6_K; normalization tensors are F32. The 8B/32B models keep a separate vocabulary output matrix, while 4B reuses its embedding.

The pinned block definitions allocate scales and packed codes in addition to quantized values: Q4_K uses 144 bytes per 256 weights, or 4.5 bits per weight; Q6_K uses 210 bytes, or 6.5625 bits. These are storage formats, not a new network topology. [GGML block definitions](https://github.com/ggml-org/llama.cpp/blob/0e66caddc/ggml/src/ggml-common.h) and [type identifiers](https://github.com/ggml-org/llama.cpp/blob/0e66caddc/ggml/include/ggml.h).

An audit caveat: the Qwen directory `general.name` strings contain **AWQ-related wording**, despite the physical tensor types above. Those strings do not establish an AWQ calibration procedure, nor prove a particular sequence of conversions. We should verify a floating-point parent and reproducible conversion before attributing poor results to architecture or capacity. This observation alone establishes neither harmful double quantization nor an incorrect checkpoint.

Embedding tying is another existing form of parameter sharing: the inspected 4B file has one 388,956,160-element vocabulary matrix and no separate output tensor. Further tying that same matrix cannot save it twice. A compressed file on disk that is fully expanded before inference can save distribution space without reducing inference working memory.

## The KV cache is a separate representation

Keys and values from earlier tokens are retained so generation does not recompute all previous attention projections. They are activations, not learned weights. For these full-attention Qwen models, a single-sequence F16 capacity calculation is:

`KV bytes = layers × context_tokens × KV_heads × (key_dim + value_dim) × 2`

At 32,768 tokens this gives **4.5 GiB for 4B, 4.5 GiB for 8B, and 8 GiB for 32B**. These are theoretical capacity figures, not a live measurement of allocated buffers or GPU-only residency; padding, cache layout, graph buffers, and CPU/GPU placement matter. The runtime defaults K and V to F16. [Defaults](https://github.com/ggml-org/llama.cpp/blob/0e66caddc/common/common.h) and [cache implementation](https://github.com/ggml-org/llama.cpp/blob/0e66caddc/src/llama-kv-cache.cpp).

Consequently, the smaller Qwen's cache can exceed its quantized weight file in size. Weight compression alone cannot eliminate that bottleneck. Existing GQA already shares eight KV heads among 32 or 64 query heads, reducing cache relative to an otherwise equivalent full multi-head design. The original GQA research also studies conversion through uptraining, rather than assuming arbitrary head averaging preserves quality. [GQA, Ainslie et al., 2023](https://arxiv.org/abs/2305.13245).

## The other deployed structures

**Mistral 7B v0.3.** The local file stores 7,248,023,552 parameters: 32 blocks, residual width 4,096, feed-forward width 14,336, 32 query heads and eight KV heads. Its architecture tag is `llama`, so it runs through the pinned [Llama-family graph](https://github.com/ggml-org/llama.cpp/blob/0e66caddc/src/models/llama.cpp). It uses the familiar gated dense MLP and grouped attention; its directory lacks Qwen's headwise QK normalization tensors. Although sliding attention is associated with earlier Mistral releases, this exact [v0.3 configuration](https://huggingface.co/mistralai/Mistral-7B-Instruct-v0.3/blob/c170c708c41dac9275d15a8fff4eca08d52bab71/config.json) sets `sliding_window` to null. About 77.77% of its stored parameters are MLP matrices.

**Gemma 4 E4B.** The decoder GGUF stores **7,518,069,290** scalar parameters; its separate vision/audio GGUF stores **478,088,384**, totaling approximately **7.996B stored scalars**. The sidecar is about 0.990 decimal GB, and must be accounted for when loaded. The model label denotes effective parameter scale, not a four-billion-element file. The Gemma report describes E4B as about 4.5B effective out of 8B total. [Gemma 4 report, architecture and parameter table](https://arxiv.org/html/2607.02770v2#S2).

The local decoder has 42 blocks, residual width 2,560, MLP width 10,240, eight query heads, and two KV heads. Its repeating attention pattern is five 512-token local layers followed by a global layer. Local heads have dimension 256; global heads have dimension 512. Its final 18 layers share earlier local/global KV sources. The per-layer vocabulary table has shape **262,144 × 10,752**, where 10,752 = 42 × 256: **2,818,572,288 parameters**. Including associated projections/gates, this branch occupies about 38.59% of decoder parameters. It is an especially relevant embedding-compression target, unlike Qwen's MLP-dominated layout.

Gemma also uses additional normalization and a GELU-gated MLP, rather than Qwen's SiLU gate. Its E4B graph is dense; the factory's support for a different Gemma MoE variant does not make this file an MoE. The loader marks the large per-layer table for lazy reading, and later layers reuse KV of the matching attention type. These structures mean stored parameter count, active computation, and resident memory are different quantities. [Exact Gemma loader and graph](https://github.com/ggml-org/llama.cpp/blob/0e66caddc/src/models/gemma4.cpp). The evidence JSON separately describes the sidecar's 16-block vision and 12-block audio encoders; they are not part of the text-only Qwen campaign.

## Research mapped to those structures

Published retention percentages below belong to the authors' models, tasks, precision, and hardware. They do not predict our repository-repair acceptance rates. The review includes work through 2026 but is a targeted literature review, not an exhaustive systematic survey.

| Representation to compact | Relevant methods and evidence | Implication for our models |
| --- | --- | --- |
| Values in dense weight matrices | **GPTQ** uses approximate second-order information for post-training weight quantization. **AWQ** uses activation statistics and channel scaling to reduce low-bit error. Both have large-model experiments. [GPTQ](https://arxiv.org/abs/2210.17323), [AWQ](https://arxiv.org/abs/2306.00978). | Directly relevant to Q/K/V/O and MLP matrices. Fewer bits preserve parameter count. Our mixed GGUF baseline already exploits this class of savings; calibration algorithm and tensor format are separate choices. |
| Residual and activation coordinates before low-bit encoding | **QuaRot** uses coordinated rotations to reduce outliers, enabling low-bit weights, activations, and KV caches; its strong published retention result concerns Llama-2-70B. [QuaRot, NeurIPS 2024](https://proceedings.neurips.cc/paper_files/paper/2024/hash/b5b939436789f76f08b9d0da5e81af7c-Abstract-Conference.html). | Rotation before quantization is relevant to RMSNorm-based networks. It is not arbitrary rotation across RoPE, QK normalization, or a gated nonlinearity. Paper kernels and speedups do not establish P100 performance. |
| MLP neurons, attention heads, residual width, and blocks | **LLM-Pruner** removes coupled structures and recovers performance with tuning. **Sheared LLaMA** produces smaller dense target shapes through pruning and continued training. [LLM-Pruner](https://arxiv.org/abs/2305.11627), [Sheared LLaMA](https://arxiv.org/abs/2310.06694). | Actual smaller matrices fit ordinary dense execution better than zeros in unchanged matrices. MLP pruning must remove the same intermediate channels from gate/up outputs and down inputs. GQA head edits must preserve group relationships. |
| Residual representation width | **SliceGPT** rotates activation coordinates, then slices rows and columns to leave smaller dense matrices. Its reported 25% removal with high relative zero-shot retention includes Llama-2-70B and OPT-66B, with a lower retention figure for Phi-2. [SliceGPT](https://arxiv.org/abs/2401.15024). | A concrete width-compaction precedent, not evidence that the same reduction is harmless for 4B Qwen. QK normalization, residual interfaces, embeddings, and export must be handled consistently. |
| Rank of individual projection matrices | **SVD-LLM** uses activation-aware whitening and closed-form compensation; **SVD-LLM V2** allocates different compression ratios to matrices and improves truncation. [SVD-LLM](https://arxiv.org/abs/2403.07378), [SVD-LLM V2](https://arxiv.org/abs/2503.12340). | Relevant to our large rectangular MLP matrices and attention projections. A low weight reconstruction error alone is insufficient; calibration should measure the transformed activations and downstream behavior. |
| Embedding tables and tensorized matrix representations | **TensorGPT** uses tensor-train representations for GPT-family embeddings. Its large theoretical compression figures differ from the roughly 2× embedding compression associated with comparable task performance. A **2026 MPO study** replaces linear layers in a roughly 1M-parameter character model with tensor cores. [TensorGPT](https://arxiv.org/abs/2307.00526), [PicoGPT/MPO study](https://arxiv.org/abs/2603.28534). | Direct representation-compaction precedents for vocabulary matrices and Gemma's large per-layer table. Neither validates extreme compression of Qwen/Gemma coding ability. The tiny MPO model is a mechanism demonstration; contractions and tied output projection require real runtime support. |
| Repeated decoder blocks or shared layer weights | **ShortGPT** ranks layers by block influence before removal. **ALBERT** demonstrates factorized embeddings and cross-layer sharing in a trained bidirectional encoder. [ShortGPT](https://arxiv.org/abs/2403.03853), [ALBERT](https://arxiv.org/abs/1909.11942). | Depth removal reduces sequential work; weight sharing can reduce stored parameters without reducing repeated compute. Similar activations do not prove layer interchangeability. ALBERT is supporting precedent, not a tested decoder conversion recipe. |
| Nonzero entries in unchanged matrix shapes | **SparseGPT** demonstrates substantial one-shot sparsity on OPT/BLOOM, including structured patterns. [SparseGPT](https://arxiv.org/abs/2301.00774). | Sparsity needs a compact encoding and matching kernels. A zero-filled dense GGUF does not automatically shrink or run faster. Ampere's sparse Tensor Core results are not a promise for our Pascal P100. [NVIDIA hardware description](https://developer.nvidia.com/blog/nvidia-ampere-architecture-in-depth/). |
| KV cache values | **KIVI** quantizes keys per channel and values per token. **TurboQuant** uses rotated vector quantization and residual correction; its reported low-bit retention is benchmark-specific. [KIVI](https://arxiv.org/abs/2402.02750), [TurboQuant](https://arxiv.org/abs/2504.19874). | Targets the 4.5/8 GiB Qwen cache, independently of weight count. Ordinary GGML cache quantizers are not automatically implementations of these algorithms. A 2026 comparison disputes TurboQuant's advantage over earlier EDEN methods, so compare implementations rather than adopting an optimality slogan. [EDEN/TurboQuant note](https://arxiv.org/abs/2604.18555). |
| Rank and number of cached attention coordinates | **Eigen Attention** constructs low-rank attention spaces on OPT/MPT/Llama. **DeepSeek-V2** introduces learned latent KV storage; **TransMLA v5** converts GQA toward MLA and reports recovery using billions of fine-tuning tokens. [Eigen Attention](https://arxiv.org/abs/2408.05646), [DeepSeek-V2](https://arxiv.org/abs/2405.04434), [TransMLA v5](https://arxiv.org/html/2502.07864v5). | Highly relevant to the underlying GQA representation, but introduces new projections and positional-encoding constraints. Caching only a low-rank latent is a graph change, not a request flag. Qwen's QK norm needs an explicit adapter and validation. |
| Cached token positions | **SnapKV** uses observed attention patterns to select important per-head KV positions. [SnapKV](https://arxiv.org/abs/2404.14469). | Saves context state rather than weights. Source-code dependencies and rare identifiers can be lost; long-context average scores cannot certify preservation of a particular repair obligation. |
| The learned input-output function in a smaller student | **Minitron** combines width/depth/head/MLP pruning with knowledge-distillation recovery. It reports 15B→8B/4B students and substantially less training than starting each model from scratch. [Minitron](https://arxiv.org/abs/2407.14679). | The closest complete research pattern to the project objective: a compact model, measured quality recovery, and a training-cost account. Its recovery remains substantial training, not something equivalent to extra inference calls on a P100. |

The Qwen3 report itself describes strong-to-weak post-training distillation for its 4B and 8B models. Thus training-based transfer is already part of the family story. That does not establish that our 4B checkpoint was obtained by structurally pruning the particular 32B GGUF we run. They have different widths, depths, and embedding sharing. [Qwen3 distillation section](https://arxiv.org/html/2505.09388v1#S4.SS5).

### What a compact matrix representation actually entails

For a matrix `W` with logical shape `m × n`, a rank-`r` factorization stores `A[m × r]` and `B[r × n]` and computes `A(Bx)`. Storage changes from `mn` to `r(m+n)` scalars. For an 8B up-projection, `m=12288`, `n=4096`, and `r=1024` gives **16,777,216** scalars instead of **50,331,648**. That is a parameter calculation, not an accuracy or latency result. The two factors must remain factorized during execution to realize the representation saving.

Tensor trains/MPOs reshape a matrix's row and column indices into several smaller indices and store a chain of small cores. The retained bond dimensions control expressiveness and storage. A usual core-count expression is `Σ r_(i-1) m_i n_i r_i`, instead of the product of all row/column factors. Choosing a favorable reshape and rank is part of the experiment. Large parameter-count savings at tiny ranks do not imply preserved behavior.

The pinned Qwen graph expects one dense or quantized tensor for each standard projection; it does not read a chain of low-rank factors in its place. Merely saving factors under new names does not implement inference. Nor is a LoRA adapter such a replacement: the runtime computes the existing base matrix product and **adds** the adapter contribution. It retains the base matrix. [Actual `build_lora_mm` implementation](https://github.com/ggml-org/llama.cpp/blob/0e66caddc/src/llama-graph.cpp#L1922).

For coupled MLP channel pruning, the three matrices must agree on the channels removed. For head pruning, Q heads, shared K/V groups, the attention output projection, and per-head norm/RoPE dimensions must agree. Residual-width changes reach token embeddings, normalization, projection inputs/outputs, and the vocabulary head. Gemma adds per-layer embeddings and shared-cache source relationships. These are mechanical constraints on a valid model, before asking whether the valid smaller model is good.

Our pinned runtime also requires Flash Attention for a quantized **V** cache; the existing P100 control logs show a Flash Attention fallback for its deployed operating point. Consequently, a paper's quantized-KV result cannot be reproduced by blindly changing both cache-type flags here. Check supported backend combinations first, and label K-only changes separately. [Pinned cache validation](https://github.com/ggml-org/llama.cpp/blob/0e66caddc/src/llama-context.cpp#L655).

## What the current experiments can tell us

The intended mechanism for a workflow gain is better information selection, checked feedback, or search allocation. Logical agents invoke the same fixed weights; a role name is not a separately trained expert. Extra calls provide extra opportunities to find and correct errors, but can also repeat correlated mistakes or discard useful evidence during handoffs. The experiment must demonstrate the correction mechanism and its cost.

The current campaign compares fixed quantized checkpoints under workflow bundles and aggregate output-token ceilings. Useful outcomes include whether source organization, constrained edits, public feedback, or independent review helps that deployment; how much inference it consumes; and where the workflow fails. A bigger token allowance may be unspent or spent on the same unsuccessful operation. None of those outcomes measures a matrix rank, a useful pruning ratio, or recovered student capability.

Passing at a smaller parameter count would be useful, but matching an ineffective larger reference would not establish the intended quality target. Conversely, failure of these workflows does not establish that structured compression or distillation cannot work: these transformations have not been performed. Header statistics also do not establish low numerical rank. A spectrum measured on weights alone would not establish that its discarded directions are irrelevant to execution behavior.

The project should track four different objectives explicitly:

| Objective | A relevant outcome |
| --- | --- |
| Fewer stored model parameters | Measured parameter count after structural pruning, factorization, or student construction |
| Smaller deployment memory | Weight bytes **and** measured peak RAM/VRAM, KV state, sidecars, scratch, and offload |
| Less inference work or latency | Prefill/decode and end-to-end task time at a documented context, device placement, and workload |
| Comparable useful capability | Paired independently judged repairs and regressions against a demonstrably useful reference |

Quantization can improve deployment size while leaving parameter count unchanged. KV compression can reduce runtime memory while leaving all learned weights intact. Distillation can recover a student's useful behavior without reproducing each teacher matrix. Structured pruning can reduce stored dimensions but lose quality until recovery training. These are different successes, and none alone guarantees the others.

## A concrete next research design

The workflow and compression proposals share a checkpoint qualification
step and independently judged repair tasks. The companion survey
connects the serving audit to published results on small coding
checkpoints, tool interfaces, and peer evidence. [Joint evaluation plan](architecture-research-survey.md#shared-evaluation-plan)

This is a proposal, not an addition to the current queue.

1. **Establish a trustworthy parent.** Verify checkpoint/conversion provenance and a floating-point or higher-precision control on a small disjoint development panel. Verify chat templates, thinking mode, and native-tool behavior. A file hash establishes identity, not capability. Predeclare a useful parent quality target before trying to preserve it through compression.
2. **Start with the Qwen 8B MLPs.** Their two-thirds parameter share makes them a strong practical target. Keep attention head dimension and residual width fixed initially. A dense-channel sweep can use MLP widths **12,288, 10,752, 9,216, 7,680**, with the corresponding removal applied to gate/up/down. Holding all else fixed, the stored counts would be about **8.19B, 7.51B, 6.83B, 6.15B**. These are arithmetic budgets, not produced models. Include a random-removal control beside a calibration-guided selection and keep recovery-data/compute budgets matched.
3. **Compare a distinct factorization arm.** Use activation-aware SVD with per-matrix rank allocation at matched stored-byte budgets. Keep the factorized implementation explicit and compare it with a reconstructed-matrix numerical control before any task claim. Tensor-train/MPO factors are a later, separately implemented arm; do not count a small character-model result as a prediction for our decoder.
4. **Account for recovery.** Measure uncompressed parent, immediately compressed student, and recovered student. Fix the public training/calibration data and multiple recovery-compute levels in advance. Distill from a capable parent where affordable; compare with the already available native smaller checkpoint as a practical alternative. Pruning 32B directly to 8B removes roughly three-quarters of its parameters and is a much more aggressive problem than modest 8B width reduction.
5. **Treat cache compression as its own track.** Use supported K/V precisions, a fixed token/context sweep, and measured allocation before attempting latent-attention conversion. Keep rare-dependency and long-code checks. A later Gemma track should prioritize the large per-layer embedding representation and existing cache sharing; the reviewed embedding papers are precedents, not demonstrated PLE-specific conversions.
6. **Use a finite, discriminating evaluation.** Separate training, calibration, development selection, and owner-held evaluation by task/repository. Hidden evaluation feedback must not enter calibration or recovery. Record every scheduled setting, actual tokens, byte counts, latency, regressions, and unknown/interrupted costs. Repeat seeds across multiple independent repositories; publish paired outcomes and uncertainty. Report all tested compression/rank points and refine around observed changes without assuming a line, plateau, or guaranteed crossing. If the parent does not meet the useful-quality gate, resolve that first instead of launching a large compression grid.

The expected product is a **quality–memory–latency frontier with an explicit recovery-training cost**, rather than a claim that more cooperating instances of an unchanged model make its internal representation smaller. The literature provides plausible mechanisms to investigate; which one preserves our required coding behaviors remains an empirical question.

## Reproduce this inspection

No server restart or GPU access is needed:

```sh
python3 research/model_structure/inspect_gguf.py /path/to/model.gguf --output /tmp/model-structure.json
python3 research/model_structure/inspect_gguf.py /path/to/model.gguf --full-index --output /tmp/all-tensors.json
python3 research/model_structure/check_controls.py
```

Tensor categories are accounting groups, not estimates of importance. The inspector does not compute spectra, unpack weights, estimate effective active parameters, certify model provenance, or measure allocation. The committed observations cover six actual local files; regenerating them requires those authorized files. The synthetic controls require no weights. Sources are linked beside the claims; immutable implementation/configuration identities and hashes are retained in the evidence JSON. Quantized files, private mail configuration, and credentials are not included.
