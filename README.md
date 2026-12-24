# ArgTrace: When a Tool Call Resolves a Choice It Never Faced

**ArgTrace** identifies which earlier tool result can supply a later argument. Successful traces can remain ambiguous even when they recur. ArgTrace records which sources each question rules out. It suggests a source only when the same candidate survives alone after removing any one question and its value is distinguishable in the current execution.

A tool call can rule out an argument source even when the eventual winner is absent. Across questions, those exclusions can settle a choice between versions that never appeared together. ArgTrace checks whether the same version must win after deleting any single training question. If evidence conflicts or live outputs are indistinguishable, the agent receives no inferred reference.

## Pipeline

<div align="center">

| Stage | Input and decision | Output |
| :---: | :---: | :---: |
| Plan and align | Decompose the goal into dependent subtasks. Align tool descriptions with capability identities while keeping execution order in a separate store. | A ready subtask and a semantic shortlist. |
| Admit a tool | Retrieve similar descriptions. Check the interface and compare behavior on distinct inputs before sharing a capability. | A new or shared capability with an immutable tool version. |
| Update evidence | Collect argument exclusions from successful, unprompted training calls. Aggregate ordered feedback by version pair and base question. | Source constraints and transition weights published at the training barrier. |
| Bind and rerank | Resolve the live source under every single-question deletion. The teacher retains only the score adjustment common to all deletions. | An optional live reference and a ranked tool list. |

</div>

## Run the priority study

The `priority` suite compares three policies under matched collection budgets. `identification` requires the same ordered producer group. `transfer` uses constraints across groups while preserving semantic ranking. `priority` also changes the ranking when the evidence supports it. Training hides inferred suggestions. Evaluation reads the frozen bank.

Preview the study configuration and run the CPU checks from the repository root.

```bash
python -B run.py configs --suite priority
python -B test.py --pattern priorities.py
```

## Requirements

- Linux with NVIDIA drivers and a CUDA-compatible PyTorch installation.
- Distributed actor training uses 8 NVIDIA H100 GPUs connected by NVLink on a single node.
- Python 3.10 or newer, Ray, vLLM, Transformers, PyArrow, and the dependencies of the bundled SEARL runtime.
- An isolated tool-execution service, a Wikipedia retrieval service, and a separate final-scoring allocation.

Check the GPU inventory and NVLink topology on the allocated server before launching training.

```bash
nvidia-smi -L
nvidia-smi topo -m
```

The `actor_hardware` field in the configuration preview describes the target allocation. Study launch checks require eight visible H100 GPUs and reject mixed GPU models, named MIG devices, and reduced-memory slices. Verify the NVLink paths in the topology output. Keep search services outside the actor allocation.

The actor is Qwen3-4B. Tool retrieval uses e5-base-v2. The released native entry disables reward-model rollouts and uses its answer, format, and tool-call reward functions during training and online validation. Final benchmark scoring loads Qwen3-32B with the offline judge, after training or on another allocation. The upstream QwQ-32B configuration is inactive in this recipe.

## Installation

```bash
git clone https://github.com/wlz05/ArgTrace.git
cd ArgTrace
python source.py --run
python install.py --profile native
python install.py --profile native --requirements assets/deployment/requirements.txt
python install.py --profile native --requirements assets/deployment/requirements.txt --run
python -B test.py
mkdir -p outputs
```

Run `python source.py --run` after cloning or pulling source updates to restore the pinned configurations, prompts, package map, and native launch scripts. The bundled data, model, and output defaults are relative to the working directory of the corresponding launcher. The restore command refreshes recognized older bundled files and their verified source receipt, and preserves customized settings. Set `ANDROID_SDK_ROOT`, `NGINX_HOME`, or `VERL_SHM_ROOT` to override the corresponding optional system location. The command downloads no models or datasets.

The search cache defaults to `cache/rl_factory/search` and the local MLflow database to `mlruns.db`. Set `RL_FACTORY_SEARCH_CACHE_DIR` or `MLFLOW_TRACKING_URI` to override these defaults. The restored dependency list keeps package names when the original build paths supplied no version. Use a reviewed lock to pin those versions.

Run commands from the repository root in a Linux shell. Place the exact dependency lock for the selected CUDA environment at `assets/deployment/requirements.txt` before the lock-specific commands. The initial native audit reads upstream dependency declarations; the next command checks the supplied lock, and `--run` installs it. Keep the repository root on `PYTHONPATH` when invoking the bundled baseline directly. The experiment launcher sets this automatically for its workers.

## Data preparation

Use the Tool-Star reinforcement learning pool for training. Keep online validation separate from the final GSM8K, MATH500, AIME24, HotpotQA, 2WikiMultihopQA, MuSiQue and Bamboogle evaluations.

<div align="center">

| Role | Membership | Output |
| :---: | :---: | :---: |
| Training | Training records only | `assets/splits/train.parquet` |
| Validation | Fixed development questions for checkpoint selection | `assets/splits/validation.parquet` |
| Test | Held-out benchmark questions | `assets/splits/test.parquet` |

</div>

Keep each release assignment intact. Check the actual questions and task groups across roles, including online validation files whose names contain `test`. A filename alone cannot establish membership.

Prepare `assets/deployment/datasets.json` with format `searl_dataset_manifest_v1`, a mode and a `sources` array. Each source needs a unique name, a path relative to the manifest, its SHA-256 digest, format, URI, immutable revision and matching `source_split` and `split` roles. Use `source_uri` and `source_revision` for the release identifiers.

Use `author_preprocessed` for a single unmodified Parquet file per role. For `adapted_upstream`, specify the ability, `arpo` reward route and explicit JSON pointers for the question and answer. Keep answer fields out of the visible prompt, context and identifiers. Set `dataset_provenance` to the selected mode.

To check row quality before conversion, add `--inspect-fields` to the inspection command followed by the question and answer JSON pointers. The report lists one-based row numbers for repeated questions, differing answer sets and invalid fields. The command returns a nonzero status for these issues or empty input.

```bash
python assets.py --root assets --assets datasets evaluation retriever judge --mirror --run
python convert.py --inspect-source assets/data/toolstar_rl10k/grpo_mix_train.parquet --input-format parquet
python convert.py --manifest assets/deployment/datasets.json
python convert.py --manifest assets/deployment/datasets.json --output assets/splits --run
```

The asset manager downloads versioned sources into `assets/data` and the requested retriever and final judge into `assets/models`. Supply the initial Qwen3-4B actor checkpoint separately; this download command does not create its cold-start SFT weights. The optional `wiki` download retrieves source archives; prepare the corresponding corpus and matching FAISS index for the retrieval service.

The converter prepares the declared inputs under `assets/splits`; `dataset_audit.json` records the source manifest, row counts, and output checksums. Keep that metadata with the Parquet files when moving the prepared directory. Conversion writes to a new output directory. If interrupted before the audit is published, preserve that partial directory and rerun into a fresh directory, then update the experiment's dataset paths to the completed export.

### Execution Services

Set the following fields in `configs/contextual.json` before generating the study matrix:

<div align="center">

| Field | Required artifact or service |
|:---:|:---:|
| `model` and `initialization` | Common initial Qwen3-4B weights and their pretrained or cold-start provenance |
| `encoder` | Local e5-base-v2 weights used by retrieval and conditional memory |
| `datasets` and `dataset_provenance` | The three completed Parquet roles and their matching preparation mode |
| `search_url` | The running Wikipedia service's `/retrieve` endpoint |
| `isolation_config` | Actual executor endpoint, deployment identity, and enforced execution limits |
| `isolation_receipt` | Matching, current deployment inspection receipt |

</div>

The bundled retrieval server serves port 5003. Start it on its own allocation with the corpus and index built for the declared e5 encoder:

```bash
PYTHONPATH=. python baselines/SEARL-official/rag_server/retrieval.py \
  --index_path assets/wiki/e5_Flat.index \
  --corpus_path assets/wiki/wiki-18.jsonl \
  --retriever_model assets/models/e5-base-v2
```

This entry uses GPU FAISS and loads the encoder; provision its resources separately from the eight actor GPUs. Set `search_url` to an address reachable by all actor workers. A corpus and an index from different document orderings cannot be interchanged.

Provision the execution service separately. Record its endpoint and execution policy in `assets/deployment/isolation.json`. The inspection receipt in `assets/deployment/inspection.json` binds the configuration hash to the deployment, inspector, validity interval and service checks. Preparation verifies the receipt before collection.

An expired execution receipt, a broken retrieval service, or a malformed executor response stops collection. Invalid model-supplied tool arguments remain recoverable tool observations. A completed search with no matching documents is a valid empty result. Restore the inspected service before resuming from the last complete paired checkpoint; service outages do not supply tool-success evidence.

Runtime observations commit the invocation ledger, plan progress, recovery state, and proposal audit after all their checks succeed. A rejected receipt leaves those records unchanged. Each proposal audit is consumed once; a new attempt receives a new audit. Completed episodes retain their recorded outcome and reject further state updates. Cost receipts require actual token counts or measured elapsed seconds, with finite category totals and a finite whole-episode total. Teacher labels require the measured actor usage for their full episode, including trajectories that never reach the marked retrieval point.

An error while finalizing an episode, or an I/O failure while publishing a phase, stops further runtime updates, publication, and checkpoint creation. Preserve and inspect the failed attempt's partial records before replaying the affected window, then restore the last paired checkpoint in a fresh runtime. Existing phase reports are retained and require reconciliation before that phase can be published again. Validation failures detected before episode finalization leave its tentative learning records uncommitted and allow the receipt to be corrected.

## Training and evaluation

With the datasets, weights and services ready, generate the study configurations and prepare their runtimes before training.

```bash
python -B run.py configs --suite priority --run
python -B run.py prepare --suite priority --run
python -B run.py train --suite priority --run
python -B run.py status --suite priority
```

Use `--suite main` for the full memory policy and cadence controls, `--suite ablation` for training ablations, and `--suite dataflow` for the source-binding study. Keep each checkpoint paired with its own published memory and retrieval state. Set `run_root` to the selected run directory and `checkpoint` to its saved checkpoint. Use repository-relative paths throughout.

### Validation and Checkpoint Selection

Training begins with validation. The eight-GPU recipe validates and saves every two collection batches at the actor-memory barriers. Validation runs through the native reward path; candidate checkpoints retain the paired actor and memory snapshot used for that validation. Set `run_root` to the prepared ordering run directory and `checkpoint` to a saved actor and memory snapshot.

```bash
python -B experiment.py evaluate --root "$run_root" --arm teacher \
  --resume "$checkpoint" \
  --split validation --run
```

For each condition, choose the saved candidate with the highest declared validation score on the fixed validation partition. Native `val-core` metrics use `acc` when available and `reward` otherwise; keep the scoring route and aggregate selection metric the same across conditions. Record the selected paired checkpoint in `assets/deployment/checkpoints.json`. The runner uses that explicit selection.

Complete the checkpoint map for every scheduled job. Resolve prediction and result paths relative to their manifest and verify the file checksums before scoring.

### Final Benchmark Test

Run the selected checkpoint map on the fixed test partitions:

```bash
python run.py evaluate --suite priority \
  --checkpoints assets/deployment/checkpoints.json --split test --allow-test --run
```

Evaluation uses one greedy rollout per scheduled question, a frozen tool inventory, and task-private newly created tools. Failure, timeout, and missing prediction count as zero in the v2 judge manifest; duplicates and unaligned identities are rejected. The answer parser extracts the final answer, and Qwen3-32B scores binary correctness to compute pass@1 accuracy.

```bash
python judge.py --manifest assets/deployment/judge.json \
  --official-root baselines/SEARL-official --model assets/models/Qwen3-32B \
  --tensor-parallel 8 --output outputs/judging --run
python summary.py --manifest assets/deployment/results.json --output outputs/summary.json
```

## Binding across changing source sets

The `priority` suite tests this transfer under a fixed strict priority order for each consumer version, output path, required argument and scalar type. Different tasks can violate this assumption. A contradiction disables transfer for that scope. Priority describes which value to copy. Execution order is recorded separately.

### Which live versions can come first?

Let $M$ be a historical set of eligible producers and $E_M(v)$ the distinct training questions that exclude version $v$ from first place in $M$. A match with either A or B permits **one of them** to come first. It gives neither one an individual win over a third producer. For a deletion $D$ define

```math
\begin{aligned}
\mathcal D &= \{\varnothing\}\cup\{\{q\}:q\in Q\},\\
W_M(D) &= \{v\in M:E_M(v)\subseteq D\},\\
\Pi_D &= \{\pi:\mathrm{first}_\pi(M)\in W_M(D)\ \text{for every }M\},\\
F(C) &= \bigcup_{D\in\mathcal D}\{\mathrm{first}_\pi(C):\pi\in\Pi_D\}.
\end{aligned}
```

The priority solver first checks that the full history admits an order. For the live set $C$, it places admissible outside versions first, removing every historical set whose first choice is settled. Moving such a version forward preserves the first live choice. At the fixed point, each admissible live version can head a feasible completion. A bit mask runs all deletions together. A version excluded by two distinct questions cannot return after one deletion.

The reference resolver offers a proposal only when $F(C)$ is a singleton and its typed value is distinct. New versions enter the comparison as possible rivals. A full scope that exceeds the remaining comparison budget is skipped. Explicit references retain precedence.

### What changes when memory freezes?

While learning, ArgTrace unions exclusions over permutations of the same version set before applying the capacity limit. It keeps order-specific hashes for the exact-match audit. A comparison that supplies no hint today can distinguish two explanations after a later call. Dropping it on the basis of current usefulness can erase the only evidence needed for a future binding.

On first use of a published bank, `control/priority.py` compiles a relation over versions. It protects one version at a time. Any rival that becomes ready in any deletion can precede the protected version. Every other rival must follow it.

```math
\begin{aligned}
v\prec_* u &\iff \forall D\in\mathcal D,\ \forall\pi\in\Pi_D,\quad \pi(v)<\pi(u),\\
F(C)=\{v\} &\iff v\in C\ \land\ \forall u\in C\setminus\{v\},\quad v\prec_* u .
\end{aligned}
```

Here $\pi(v)$ is the position of $v$. Scan the live versions, retaining the new candidate when it precedes the incumbent. Check the survivor against all rivals. A unique winner passes both steps in at most $2(|C|-1)$ pair tests. An unseen version prevents a unique choice in a competing set.

For $m$ known versions, exact one-pass updates at fixed observation width at most $k$ with $N\geq2$ recurring question identifiers require $\Theta_k(m^k\log N)$ bits in the worst case without eviction. The frozen binding decision requires $\Theta(m^2)$ bits per scope. This counts the decision table separately from training records, version keys and audit metadata. The table answers whether a unique source exists and which one. It cannot reconstruct every admissible choice in an ambiguous set.

Each base question contributes a single unit of evidence regardless of its number of rollouts. Deleting a question removes every comparison supported only by that question. Grouping repeated observations this way prevents one trajectory from supplying its own independent confirmation.

### A teacher for retrieval

The next ready subtask supplies the semantic query. The aligned capability representation shares description and interface information. New tools enter through semantic recall, interface checks and behavioral probes. Source comparisons and ordered transition feedback stay with the exact versions.

For a proposed producer and consumer, the teacher reads their adjacent training transitions. Each question contributes at most one unit of mass across its rollouts. Let $m_q$ be the compatible, age-weighted mass and $b_q$ its signed feedback sum. Feedback comes from a subtask score when available and otherwise from terminal correctness. Let $s$ be the semantic score, $a$ the aligned query-to-capability cosine rescaled to $[0,1]$, and $\kappa>0$ the semantic prior weight.

```math
\begin{aligned}
z_D &= \frac{\kappa s+a\sum_{q\notin D}b_q}
                 {\kappa+a\sum_{q\notin D}m_q},\\
s' &= \min\left\{\max_{D\in\mathcal D}z_D,
                 \max\left\{s,\min_{D\in\mathcal D}z_D\right\}\right\}.
\end{aligned}
```

The teacher applies only the score change common to every deletion. One supporting question or conflicting directions leave the score unchanged. It reranks the semantic shortlist without extra rollouts. This is a per-tool score rule. The final top-k order can change. Transition feedback measures observed outcomes, while the reference test measures consistency with prior copies.

The `priority.scopes` counts in `retrievals.jsonl` describe the recalled candidates before top-k selection. An `exact` scope already suffices on its own. A `transfer` scope uses comparisons from other orders or sets. For `unpaired`, at least one live rival never shared a retained informative comparison with the winner. The remaining counts distinguish contradictions, unresolved choices and live value ties. The final hint count can be smaller after explicit-reference precedence, disagreement across paths and top-k filtering.

### Do references need evidence from calls without their source?

For a stable winner, compile a second row using only historical sets containing that winner. Removing constraints preserves the winner as a possible choice. If a rival reappears, the omitted sets were necessary. This can happen even when the two versions appeared together.

Use one frozen priority checkpoint and a single split. Both conditions use the same ranking policy. After top-k selection and slot resolution, `anchored` hides only proposals that need those omitted sets. `deployed` shows them. Explicit references and the remaining proposals stay visible.

```bash
for mode in anchored deployed; do
  python -B experiment.py evaluate --root "$run_root" --arm teacher --resume "$checkpoint" \
    --split validation --operand-probe "$mode" --run || exit 1
done
```

Judge the two complete answer exports together under `anchored` and `deployed` with one sample per question. Pass the attempt directories and the resulting judge directory to the report.

```bash
python -B binding.py outside --input "$anchored_attempt" --deployed "$deployed_attempt" \
  --judge "$judge_output"
```

The report checks the checkpoint, runtime, export and score identities. It pairs every question and separates equal first opportunities, mismatches and questions without an opportunity. Matching uses the turn, history, calls, ordered candidates and pre-mask hints. Each group's gains minus losses divided by the full question count sum to the overall accuracy difference. Successful reference use and final answer correctness are recorded separately. Later calls may diverge.

## Identifying a source across questions

The `identification` suite keeps tools in semantic order. The stage controller hides learned hints during training, including hints from confirmed transfers. The actor can still write explicit references. Only successful training episodes contribute evidence. The source rules use these observations to suggest a live argument at evaluation time.

<div align="center">

| Step | Equations | Implementation |
| :---: | :---: | :---: |
| Construct comparable observations | (1)–(4) | `_contrast_sources`, `_group_values`, `record_matches` |
| Identify a stable source | (5)–(9) | `record_exclusions`, `identify_sources` |
| Compare evidence rules | (10)–(12) | `identify_sources`, `identification_effects` |
| Resolve a live reference | (13)–(15) | `fit_identification_banks`, `_match_choices`, `operands` |
| Test a source substitution | (16) | `replay_source`, `match_panel` |

</div>

### Construct comparable observations

**Visibility.** Fix a consumer version $c$ and required argument $s$. For each successful, registered consumer call $i$ in a successful training episode, the decision frontier $f_i$ counts the calls already visible, indexed from zero. Call $j$ used version $v_j$ and returned $y_j$. The predicate $\mathrm{ok}_j(p)$ requires a known version, a successful call and an available scalar result at JSON Pointer $p$. The predicate $\chi_s$ checks the input contract and the observed literal's scalar type $\kappa$.

```math
\begin{aligned}
L_i(v,p) &= \{j<f_i \mid v_j=v,\ \mathrm{ok}_j(p)\},\\[2pt]
V_i(p) &= \{v \mid \exists j\in L_i(v,p),\ \chi_s(y_j[p])=1\}.
\end{aligned}
\tag{1}
```

**Eligibility.** Each compatible producer must resolve to a single call $j_v$ at that path. Let $h$ be the canonical JSON hash and $\mathcal H_j^{\mathrm{in}}$ the set of hashes of scalar inputs to call $j$. Reject the entire group if any producer fails the checks below. Dropping one ambiguous rival could create a spurious unique match.

```math
\begin{gathered}
\lvert V_i(p)\rvert\ge 2,\\[2pt]
\forall v\in V_i(p),\quad
\begin{cases}
L_i(v,p)=\{j_v\},\\[2pt]
h(y_{j_v}[p])\notin \mathcal H_{j_v}^{\mathrm{in}}.
\end{cases}
\end{gathered}
\tag{2}
```

**Literal matching.** Keep versions in prefix order as $\mathbf V_g$. The group key is $g=(c,p,s,\kappa,\mathbf V_g)$ and $V_g$ denotes the underlying set. For a required field with no explicit binding, match its integer, floating-point or nonblank string argument $a_i$ against the candidate outputs.

```math
\begin{aligned}
x_{i,v} &= y_{j_v}[p],\\[2pt]
A_i(g) &= \{v\in V_g \mid h(x_{i,v})=h(a_i)\}.
\end{aligned}
\tag{3}
```

An all-equal match excludes nobody. A partial match can exclude rivals without naming a unique source. An empty match contradicts every fixed source in the group. Direct input echoes are filtered, but a shared input can still cause two outputs to agree.

**Base questions.** Let $I(g)$ index the group's eligible observations and $I_q(g)$ those from base question $q$. Repeated rollouts can narrow one question's set without creating independent questions.

```math
\begin{aligned}
Q_g &= \{q \mid I_q(g)\ne\varnothing\},\\[2pt]
S_q(g) &= \bigcap_{i\in I_q(g)} A_i(g).
\end{aligned}
\tag{4}
```

An intersection over an empty family is $V_g$ throughout.

### Identify a stable source

For each producer $v$, collect the distinct questions that exclude it. A single-deletion test only needs to distinguish zero, one and at least two exclusions.

```math
\begin{aligned}
E_g(v) &= \{q\in Q_g \mid v\notin S_q(g)\},\\[2pt]
d_g(v) &= \min\{2,\lvert E_g(v)\rvert\}.
\end{aligned}
\tag{5}
```

The streaming update starts with $W_0(v)=\varnothing$. Let $q(i)$ denote the base question hash. The operator $\operatorname{First}_2$ retains the two smallest distinct hashes, or all available hashes if fewer.

```math
\begin{aligned}
U_i(v) &=
\begin{cases}
\{q(i)\} & v\notin A_i(g),\\[2pt]
\varnothing & v\in A_i(g),
\end{cases}\\[3pt]
W_i(v) &= \operatorname{First}_2\!\bigl(W_{i-1}(v)\cup U_i(v)\bigr).
\end{aligned}
\tag{6}
```

After $n$ observations, $|W_n(v)|=d_g(v)$ regardless of arrival order. Inserting another hash cannot bring a discarded larger hash back into the first two. With $m$ producers, each group stores at most $2m$ exclusion hashes plus a singleton mask and bounded metadata. Evidence storage is $O(m)$ per group.

Assume one fixed producer supplies the argument by direct copying. The viable versions are precisely the ones never excluded.

```math
\begin{aligned}
C_g &= \bigcap_{q\in Q_g} S_q(g)\\[2pt]
    &= \{v\in V_g \mid d_g(v)=0\}.
\end{aligned}
\tag{7}
```

An empty set signals a conflict. Multiple survivors leave the source unresolved. **Deleting a question restores exactly the rivals excluded by that question alone.** Remove all rollouts of question $q$ together to obtain $C_g^{(-q)}$.

```math
\begin{aligned}
C_g^{(-q)}
    &= \bigcap_{r\in Q_g\setminus\{q\}} S_r(g)\\[2pt]
    &= C_g\cup\{v\in V_g \mid E_g(v)=\{q\}\}.
\end{aligned}
\tag{8}
```

For a fixed group with $C_g=\lbrace u\rbrace$, the same unique version survives every single-question deletion if and only if each rival has at least two distinct exclusion witnesses. The default readout returns $\bot$ when it abstains.

```math
\widehat v_{\mathrm{stable}}(g)=
\begin{cases}
u & C_g=\{u\},\ \min_{v\ne u}d_g(v)=2,\\[2pt]
\bot & \text{otherwise}.
\end{cases}
\tag{9}
```

**Proof.** A unique survivor means every rival has at least one exclusion. If a rival has exactly one, (8) restores it on deletion of that question. With at least two per rival, the added set in (8) is always empty. This argument fixes the group and deletes evidence only. It gives no guarantee about retraining, capacity changes or correctness on future tasks. The regression test checks the compact rule against exhaustive deletion.

### Evidence controls

The controls share the evidence in (1)–(7). Let $J_g$ index observations that individually identify a single source. Intersecting these matches checks whether they agree. With no such observations $D_g=V_g$.

```math
\begin{aligned}
J_g &= \{i\in I(g) \mid \lvert A_i(g)\rvert=1\},\\[2pt]
D_g &= \bigcap_{i\in J_g} A_i(g).
\end{aligned}
\tag{10}
```

The `gated` control also requires an all-equal observation from a different base question. Let $F_g$ index all-equal observations.

```math
\begin{aligned}
F_g &= \{i\in I(g) \mid A_i(g)=V_g\},\\[2pt]
B_g &= \mathbf{1}\bigl[\exists (i,j)\in F_g\times J_g:\ q(i)\ne q(j)\bigr].
\end{aligned}
\tag{11}
```

Write $\operatorname{one}(S,P)$ for the sole element of $S$ if $S$ is a singleton and $P$ holds. Otherwise return $\bot$. An omitted predicate is true. Compare these three controls with `stable` in (9).

```math
\begin{aligned}
\widehat v_{\mathrm{gated}}(g)
    &= \operatorname{one}(D_g,\, B_g=1),\\[2pt]
\widehat v_{\mathrm{separation}}(g)
    &= \operatorname{one}(D_g),\\[2pt]
\widehat v_{\mathrm{joint}}(g)
    &= \operatorname{one}(C_g).
\end{aligned}
\tag{12}
```

<div align="center">

| Comparison | What changes | What to measure |
| :---: | :---: | :---: |
| `gated` to `separation` | Remove the independent all-equal requirement | Which correct and incorrect suggestions become available? |
| `separation` to `joint` | Use every match set | Separate new choices from complementary evidence and withdrawals due to contradictions. |
| `joint` to `stable` | Require survival after one question is removed | How many decoys and correct suggestions are withdrawn? |

</div>

Within one fixed group, `stable` can only keep or withdraw the `joint` choice. Several groups can compete for the same field at deployment. The final hint can therefore change even when each individual group obeys this property.

### Resolve a live reference

The four readouts share the actor, training history, confirmed links, retained groups and call budget. At publication, keep up to 2,048 groups by hash. Groups containing only all-equal observations remain unpublished. Each consumer receives at most $L$ groups. Prefer groups able to advise at least one readout and break ties by group hash. Validation and ordinary evaluation use the frozen `stable` bank by default. The earlier `dataflow` and `witnesses` suites retain separate protocols.

**Live check.** Semantic retrieval exposes up to $K$ tools. For a visible consumer, let $u=\widehat v_\pi(g)$ be the winner under readout $\pi$. Rebuild the ordered producer group on prefix $H$ using the stored type and current input contract. Compute $M_H(u)$ only after a winner exists and the ordered versions match.

```math
\begin{aligned}
M_H(u) &= \{v\in V_g \mid h(x_{H,v})=h(x_{H,u})\},\\[2pt]
\operatorname{admit}_\pi(g,H)
&\iff u\ne\bot\\[2pt]
&\quad{}\land \mathbf V_g(H)=\mathbf V_g\\[2pt]
&\quad{}\land M_H(u)=\{u\}.
\end{aligned}
\tag{13}
```

**Reference construction.** For the published groups $\mathcal B_{c,s}$ targeting field $s$, let $\ell_H(g)$ be the current call ID of the winner and $p_g$ the result path. Deduplicate proposals by call ID and path. No historical result value is copied into a new episode.

```math
\begin{aligned}
\mathcal A_s(H)
    &= \{g\in\mathcal B_{c,s} \mid \operatorname{admit}_\pi(g,H)\},\\[2pt]
\mathcal P_s(H)
    &= \{(\ell_H(g),p_g) \mid g\in\mathcal A_s(H)\}.
\end{aligned}
\tag{14}
```

**Field priority.** Let $\mathcal E_s$ be the set of eligible confirmed references and $\mathcal P_s$ the proposals in (14). Follow the required-field order $\prec$ in the tool schema.

```math
\begin{aligned}
T_E &= \{s \mid \lvert\mathcal E_s\rvert=1\},\\[2pt]
T_P &= \{s \mid \mathcal E_s=\varnothing,\ \lvert\mathcal P_s\rvert=1\},\\[3pt]
s^\star &=
\begin{cases}
\min_{\prec} T_E & T_E\ne\varnothing,\\[2pt]
\min_{\prec} T_P & T_E=\varnothing,\ T_P\ne\varnothing,\\[2pt]
\bot & \text{otherwise}.
\end{cases}
\end{aligned}
\tag{15}
```

A field with conflicting confirmed references cannot fall back to a proposal. If $s^\star=\bot$, the tool receives no hint. Otherwise the actor can use or decline the single suggested `__searl_result_ref__` with its live `call_id` and `path`. The runtime resolves the chosen reference and checks the consumer contract.

Vary retrieval depth $K$ and per-consumer memory capacity $L$ independently. The default settings are `top_k=3` and `limit=64`. At publication, confirmed links and inferred groups each have a per-consumer limit of $L$.

### Test a source substitution

Freeze the checkpoint, prefix, consumer $F_c$ and other arguments $a_{-s}$. Independently review the correct value $a_s^+$, a same-type decoy $a_s^-$ and the output predicate $\mathcal O_q$. Both isolated calls must succeed and replaying the natural argument must reproduce the original result. Among these valid replays, define

```math
\begin{aligned}
z_q^\pm &= \mathcal O_q\!\bigl(F_c(a_{-s},a_s^\pm)\bigr),\\[2pt]
\operatorname{sensitive}(q) &\iff (z_q^+,z_q^-)=(1,0).
\end{aligned}
\tag{16}
```

The pair $(1,1)$ is invariant under the predicate. Record unreachable calls, failed executions, changed natural results and failed positive controls separately. On sensitive questions, select from every compatible source for the reviewed slot in the prefix before looking up the labels. Count correct choices, decoys, other sources and abstentions separately. Report coverage over all sensitive questions and conditional rates over actual choices. Leave ratios undefined for empty denominators.

### Replay an existing checkpoint

Withhold inferred hints during source replay. Collect complete validation traces with `--collect-source-traces` and score them as `withheld`. On the disjoint test split, seal independently reviewed cases and record substitution decisions with `--source-choices`. Both attempts must share a checkpoint, code and environment. A saved pair graph alone cannot recover the alternatives visible at each decision.

```bash
python -B binding.py identifypilot --input "$validation_trace_attempt" \
  --against "$test_source_attempt" --judge "$validation_judge" --checkpoint "$checkpoint" \
  --output outputs/identification-pilot.json --run
```

This diagnostic fits the four rules to successful validation traces and scores the same test prefixes without loading model weights. It lets every visible compatible source compete before looking up the reviewed pair. The report separates correct choices, decoys, other sources and abstentions. It measures source selection only.

### Measure end-to-end task success

Train the shared actor with the identification suite.

```bash
for stage in configs prepare train; do
  python -B run.py "$stage" --suite identification --run || exit 1
done
```

Set `run_root` to the prepared identification run directory and `checkpoint` to its final scheduled checkpoint. Withhold hints, seal the test cases and complete the substitution replay. Set `cases` to the manifest and `test_source_attempt` to the completed replay directory. Deploy each readout on the full split.

```bash
for arm in gated separation joint stable; do
  python -B experiment.py evaluate --root "$run_root" --arm teacher --resume "$checkpoint" \
    --split test --allow-test --operand-probe deployed --source-probe "$cases" \
    --witness-arm "$arm" --run || exit 1
done
```

Score the four answer exports in one judge run under their readout names. Pass the four completed attempt directories and the judge output to the replay command.

```bash
python -B binding.py identifyfinal --input "$gated_attempt" --against "$separation_attempt" \
  --joint "$joint_attempt" --stable "$stable_attempt" --source-replay "$test_source_attempt" \
  --judge "$test_judge" --checkpoint "$checkpoint" --output outputs/identification-final.json --run
```

Read `task_success` on the full split first. The `effects` section tracks changes in source decisions, actual argument use and paired task outcomes. The `complementary_stable` and `complementary_fragile` groups isolate unique sources recovered entirely from ambiguous observations. The `unmatched` group isolates violations of the copy rule. Compare coverage alongside wrong choices to distinguish corrections from withdrawals.

Use the full test split for the main effect, including questions without hints and parsing failures. Paired summaries match question hashes and sample indices, average attempts within each question and bootstrap whole questions for a 95% percentile interval (2,000 resamples). Questions with changed fixed-prefix choices form a secondary diagnostic.

## Dataflow Memory

This section covers the earlier pairwise experiments. For cross-trajectory elimination, use the identification suite.

The `dataflow` suite learns pairwise relations between producer results and consumer arguments. An explicit reference records which result supplied an argument, even when unrelated calls intervene.

Two tools can return the same varying value because they share an input. A sequence of successful literal matches can leave both sources plausible. ArgTrace records an alias when two compatible results at the same output path match the same argument. It records separation when both producers are present and only one result matches. An alias and a separation from different successful base questions qualify the winning source for a provisional hint against that specific rival. Both producers must precede the consumer decision. Direct input echoes supply neither witness.

A hint can cause the transfer that later appears to confirm it. ArgTrace fixes provisional-hint visibility for each base question within a training run, shared by every rollout and revisit of that question. When the frozen bank contains proposals, only the arm assigned to withhold provisional hints can supply new literal candidates or confirm links with actual transfers. The other arm still executes, supplies actor training feedback, and logs hint use. Both arms can initialize the bank while it contains no proposals. Validation and test present the deployed hints and provide no memory updates.

The paired checkpoint retains a bounded set of pending source pairs and question fingerprints, so alias and separation evidence can arrive in different windows. Phase reports distinguish alias-only, separation-only, and same-question pending support. Stored links contain field paths and tool versions, with a rival identity for provisional comparisons. Older banks keep their original evidence format. Use a fresh study root for the separation rule. A true execution receipt records the actual transfer in a successful episode. The effect on task success is measured by the separate exposure test.

At execution, the actor sees the semantic tool list and optional references into its current results. A provisional hint requires the winning source and its rival to resolve to one call each, with different current values. Confirmed hints take precedence. Multiple eligible references to the same slot leave the slot unhinted, even when the references currently have equal values. The argument resolver dereferences the chosen call ID and JSON Pointer before applying ordinary input checks.

ArgTrace stores a producer version and output path together with a consumer version and argument slot. The actor can use that relation after unrelated calls have intervened, once the current episode has a compatible result.

A source substitution probe keeps the execution prefix fixed and changes which available result supplies the argument. Replaying the consumer isolates the effect of the source choice from tool order and hint exposure.

<div align="center">

| Condition | What the actor receives |
|:---:|:---:|
| `searl` | The pinned SEARL tool graph and native actor cadence |
| `pace` | The same SEARL tool graph with the two-batch actor cadence |
| `evocond` | The original relation-ordering policy |
| `references` | Semantic tools and the explicit reference syntax |
| `explicit` | The same interface with hints learned from explicit transfers |
| `recurrence` | Confirmed hints and provisional hints from distinct literal values on two base questions |
| `dataflow` | Confirmed hints and provisional hints supported by alias and separation across base questions |

</div>

Run the existing `configs`, `prepare`, `train`, and `evaluate` stages with `--suite dataflow` on a fresh study root. Start every condition from the same weights and splits. Phase reports distinguish pending candidates, new proposals, confirmations, and write-eligible rollouts. The summary compares `dataflow` with `recurrence`, explicit-only learning, SEARL, and its cadence control. Each contrast covers the complete policy, including its candidate eligibility and trained actor. Read the hint coverage and source replay reports alongside pass@1 to locate any change.

### Fixed-checkpoint dataflow evaluation

Choose one paired `dataflow` checkpoint on validation. Set `run_root` and `checkpoint` to the run directory and its selected checkpoint. Use the same split in each cell. All cells use semantic ordering, the same reference syntax and the same read-only memory snapshot. `withheld` hides all learned hints, `confirmed` shows only those verified by explicit transfers, and `deployed` additionally shows eligible proposals.

```bash
for mode in withheld confirmed deployed; do
  python -B experiment.py evaluate --root "$run_root" \
    --arm teacher --resume "$checkpoint" \
    --split validation --operand-probe "$mode" --run || exit 1
done
```

Final test uses the locked checkpoint and `--split test --allow-test`. Each attempt exports its answers, checkpoint and split fingerprints, and the first eligible prompt history and ordered-candidate fingerprints for each hint tier. Use the three answer exports in the standard judge manifest with condition labels `withheld`, `confirmed`, and `deployed`.

```bash
python -B binding.py operands --input "$withheld_attempt" --confirmed "$confirmed_attempt" \
  --deployed "$deployed_attempt" --judge "$judge_output"
```

Supply the completed attempt directories and the offline judge output. The primary contrasts cover every scheduled question. The first-eligible comparison also reports matched prefixes, cases without an opportunity, and mismatches. A reference match measures successful use of the suggested source. Scored answer pairs measure the benefit of offering it. The first-eligible subset describes where the guidance could be tested at the same decision, while the full-split comparison measures its deployment effect.

### Same-type source substitution

#### Prepare reviewed cases from a frozen checkpoint

Reuse a completed attempt with a structured source trace. If a checkpoint and older answers are available, collect a fresh call ledger from those same saved weights. An answer export alone has no resolved argument, source-call, or decision-frontier record.

```bash
python -B experiment.py evaluate --root "$run_root" --arm teacher --resume "$checkpoint" \
  --split validation --operand-probe withheld --collect-source-traces --run
python -B binding.py mine --input "$trace_attempt" --output "$candidates" --run
```

Mining pairs two earlier successful calls that received an identical text or numeric input. It proposes same-type outputs for an observed consumer slot and retains both distinct-value pairs and equal-value controls. The packet shows source names, paths, and candidate values without assigning a correct source or including the consumer result, the model's hint, or the final answer. The miner caps each question at eight pairs of each kind and inspects up to 24 text or numeric input or output fields per call.

For each retained pair, bind the gold review to an independently checked task record. Store its checksum and the paths to the correct and distractor values. Keep this review outside the agent prompt. Set `trace_attempt` to the completed trace directory, `gold_review` to the review manifest and `cases` to a new output path.

The `correct`, `decoy`, and `truth` pointers address the question's reference object. The oracle `path` addresses the consumer result. `correct_index` selects one of the packet's two sources by zero-based position. Shared-input `paths` follow the packet's source order, so the reviewer can select the actual shared task input when both tools also share defaults. Keep exact JSON types in the reference. Sealing re-mines the original attempt, checks both values and the shared input against the independent reference, and freezes at most one reviewed pair per question. The seal includes the predecision ledger and the untouched arguments. Replay mismatches stay in the scheduled denominator.

```bash
python -B binding.py seal --input "$trace_attempt" --gold "$gold_review" --output "$cases" --run
```

The sealed case file is locked to the originating checkpoint and split. Keep distinct-value case results conditional on the annotated reachable subset. Equal-value controls quantify the ambiguity in the original traces and stay outside the substitution manifest. Freeze the model and selection rule before preparing final-test cases, and retain the main benchmark scores on the full split.

#### Run the source substitution

Annotate a question from the frozen split with the correct source, a same-type distractor, and an independent check on the consumer result. Use the normalized question SHA-256 and immutable version IDs. Occurrences are one-based within each tool version in the execution ledger, including registered creation calls. The consumer itself must be an ordinary call to an admitted isolated tool. The optional shared-input pointers identify the input field whose value the two producer calls must share.

```bash
python -B experiment.py evaluate --root "$run_root" --arm teacher --resume "$checkpoint" \
  --split validation --operand-probe withheld --source-probe "$cases" --run
python -B binding.py sources --input "$completed_attempt"
```

The actor runs once. Both source values must be present before it chose the consumer call. After the episode, the evaluator repeats that exact tool version in isolation with its other resolved parameters fixed. The natural call must match one arm's value and its replay must reproduce the natural result. A scored pair is sensitive if only the annotated source satisfies the oracle and invariant if both satisfy it. The report separates hint choices on these two groups and counts what choosing the most recent of the same two sources would select. Equal values, missing calls, input mismatches and failed controls stay in the scheduled denominator with their status. The ordinary paired evaluation measures the effect of showing hints on whole-task success.

#### Match shared and disjoint inputs

Pass `--match-inputs` to both `binding.py mine` and `binding.py seal`. The miner adds distinct-value pairs where both producers have observed scalar inputs with no exact value in common. Both input lists must fit the scan limit. Set `shared_input` to `null` when reviewing a `disjoint` candidate and verify both sources and the consumer predicate against the independent reference as usual. Shared candidates retain the pointer-based check. Replay verifies the recorded input condition again.

The `sources` report matches sealed questions by producer and consumer versions, argument, value type, prefix length, and number of same-type output fields within the scan limit. Matching uses those attributes before consulting replay results. The report retains unmatched cases and shows the wrong-value difference among pairs where both substitutions establish a sensitive slot. The mining report gives candidate coverage over the full scheduled split. Input disjointness describes the two calls' observed arguments and leaves earlier common causes open.

### Matched source choices

Train `dataflow` from a fresh study root with this version. The checkpoint saves a Recurrence shadow bank alongside ArgTrace. Both banks learn from the same write-eligible training episodes and predecision call frontiers. The shadow bank stays out of actor prompts. Earlier checkpoints without this bank can still run the ordinary source substitution test. The matched comparison requires the shadow bank from training.

Use the same checkpoint for trace collection, case sealing, and source replay. Add `--source-choices` to the sealed source replay. Run the offline scorer from the completed attempt after the actor releases its GPU allocation.

```bash
python -B experiment.py evaluate --root "$run_root" --arm teacher --resume "$checkpoint" \
  --split validation --operand-probe withheld --source-probe "$cases" --source-choices --run
python -B binding.py choices --input "$completed_attempt" --checkpoint "$checkpoint" \
  --tensor-parallel 1 --context 16384 --output "$choice_report" --run
```

The source choice command verifies the exact paired checkpoint. It merges the actor shards locally with the vendored verl converter and uses those weights for the source choice scorer. The temporary merged model uses the report directory's disk and is removed when scoring exits. The score command without `--run` checks the attempt, eligible cases and model identity without loading the model. Use a new report file and set `--tensor-parallel` and `--context` to fit the scoring allocation.

### Equal-count evidence replacement

Collect hints-withheld validation traces and score their frozen answer export with judge arm `withheld`. Separately collect test traces, seal independent source cases, and complete the test substitution with `--source-choices`. Use one checkpoint, one execution configuration, and disjoint question IDs for both splits. The witness comparison reads these completed attempts and the validation judge directory.

```bash
python -B binding.py witnesses --input "$validation_trace_attempt" \
  --against "$test_source_attempt" --judge "$validation_judge" \
  --checkpoint "$checkpoint" --output "$witness_report" --run
```

For each fixed producer pair and consumer slot, both temporary banks receive two successful validation questions. They share one equal-value witness. One bank receives another equal-value witness, and the other receives a separating witness. The replacement is fixed by validation question hash. Both banks use the deployed proposal rules to choose on the same frozen test prefix. The report gives full-split and reviewed-case coverage, correct and wrong choices, abstentions, and families with competing separation directions. A recency baseline chooses the latest of the same two sources without using the witnesses. The diagnostic measures source-choice transfer conditional on the frozen validation evidence. It uses completed executions and runs without loading or updating model weights.

### Train and deploy equal-count witness banks

The `witnesses` suite trains one shared actor from the configured initialization. Both banks use successful training rollouts from this run. The actor trains with common explicit references, and the paired literal proposals stay hidden. At each checkpoint barrier, the two banks share the same explicit links and train on two distinct base questions per eligible source pair. The `alias` bank receives two equal-value witnesses. The `separated` bank substitutes one separating witness for the second equal-value witness. The barrier saves the evidence pool, both bank fingerprints, and the cumulative training rollout and tool counts. Repeated rollouts of the same question contribute at most one witness to a source pair.

```bash
for stage in configs prepare train; do
  python -B run.py "$stage" --suite witnesses --run || exit 1
done
```

Set `run_root` to the prepared witnesses run directory. Use its final scheduled checkpoint for both deployments. With that checkpoint, collect hints-withheld test traces, mine and seal cases, then complete the hints-withheld substitution with `--source-choices`. All test commands use `--split test --allow-test`. These replays establish which slots are sensitive and record the frozen prefixes for comparing the learned banks.

```bash
for arm in alias separated; do
  python -B experiment.py evaluate --root "$run_root" --arm teacher --resume "$checkpoint" \
    --split test --allow-test --operand-probe deployed --source-probe "$cases" \
    --witness-arm "$arm" --run || exit 1
done
python -B binding.py witnessfinal --input "$alias_attempt" --against "$separated_attempt" \
  --source-replay "$source_replay_attempt" --judge "$test_judge" --checkpoint "$checkpoint" \
  --output "$final_report" --run
```

Score the two deployed answer exports as `alias` and `separated` in one test judge manifest. The two arms share the trained checkpoint, semantic tool list, and per-episode tool and generation limits. The report verifies the saved banks and scheduled questions, compares source choices on identical replay prefixes, and reports paired pass@1 on the complete split. It also gives joint choice and task transitions on the independently verified sensitive cases. The two deployed executions can take different paths after receiving their respective hints.

The offline `binding.py witnesses` report also includes a two-question control, `two_separations`. It takes the first two unambiguous separating questions by validation hash, even for pairs with no equal-value history. Disagreement forces abstention. Its `matched_comparisons` evaluates two equal observations, one equal and one separating observation, and two separating observations on exactly the same eligible test questions. The mixed and separation-only conditions share their first separating question. This pairwise replay complements the full-prefix deployments above.

### Does a source rule survive a change in call order?

Both `identity` and `consensus` learn from the same successful trajectories. A family fixes the consumer version, required slot, producer versions and output path. A separating observation records which producer ran earlier and which distinct value the consumer used. The learner considers families with such observations on at least two different questions. Equal returns, direct input echoes and repeated occurrences of a producer field supply no directional evidence. This comparison conditions on the observed argument matching one of the two values.

The four candidate rules select A, B, the earlier call, or the later call. Consensus issues a provisional reference when every rule consistent with training selects the same current call. The actor keeps control of the tool argument. Both deployments retain the same explicit references and use the same family capacity and call budget.

### Scope of conflicting evidence

The four rules cover all deterministic mappings from two observed orders to two sources. A conflict in one order rules out every complete mapping. The `conditional` bank learns a separate decision for each order. It offers a reference when at least two distinct successful training questions in the current order support the same source and all recorded separating outcomes in that order agree. Repeating a question leaves the support for each source unchanged. A question with opposite outcomes in a given order records a conflict there. The other order retains its own evidence. Recommendations remain provisional because future tasks can differ within either order.

The `pooled` bank shares support across the two orders when both have been observed and every separating outcome in both orders selects the same producer. It counts the union of question IDs against the same minimum of two. Repeating one question in both orders still supplies only one independent witness. When either order is unobserved or the orders disagree, the bank uses the decision learned for the current order. All banks use the same reference syntax. The pooling rule runs once when the bank is fitted.

<div align="center">

| Comparison | Question |
| :---: | :---: |
| `identity` vs `consensus` | What changes when an order-specific decision can replace an unconditional source? |
| `consensus` vs `localized` (`min1`) | Does confining a conflict to its observed order recover useful guidance? Both use the same eligible families and can act on one separating question in the current order. |
| `localized` vs `conditional` (`min2`) | What does requiring a second independent question in the current order change in live execution? Both keep conflicts local. |
| `min1` vs `min2`, `min4`, `min8` | How much source coverage and error change as same-order support rises? The recorded observations and admitted families are fixed. |
| `consensus` vs `conditional` | What is the combined effect of changing the conflict scope and the minimum support? |
| `conditional` vs `pooled` | Can the same number of independent questions cover more source choices when both observed orders agree on a producer? |

</div>

**Existing traces.** Use the validation and test artifacts from the equal-count diagnostic above. A study judge manifest with a single `withheld` arm is accepted for validation. This pilot fits literal rules on successful validation questions and scores choices on untouched test prefixes without loading an actor.

```bash
python -B binding.py orderpilot --input "$validation_trace_attempt" --against "$test_source_attempt" \
  --judge "$validation_judge" --checkpoint "$checkpoint" --output "$order_report" --run
```

The pilot reports correct choices, wrong choices and abstentions for all four prespecified minimums on the same replay-sensitive test cases. It also reports the fraction of cases with a choice and the error rate among choices. The error rate is undefined for an arm with zero choices. The conflict breakdown separates disagreement in the current order from disagreement confined to the other order. The deployment minimum of two is fixed before test and the sweep is descriptive. Every point on the sweep uses the same family admission rule of at least two separating questions across both orders. The minimum of one varies support within an admitted family. The `agreement_pooling` run compares the two banks on the same prefixes and scores the additional recommendations.

**Learning from ambiguous copies.** The same `orderpilot` command also reports `full_prefix`. It reconstructs groups from successful validation traces. Each group fixes the consumer version, required argument, output path, scalar type and ordered list of compatible producer versions visible before the decision. A repeated producer at that path or a direct input echo excludes the group. Explicit references have their own receipts. Literal values that match none or all of the group contribute no evidence.

For question $q$, let $S_q$ be the intersection of its informative match sets across calls and rollouts. Each question contributes once. All three rules share the same retained groups and require support from at least two different questions.

<div align="center">

| Rule | Source suggested |
| :---: | :---: |
| `singleton` | The unanimous source across calls with a unique match, supported by at least two questions. |
| `frequency` | The unique source appearing in the most question sets, with at least two votes. |
| `intersection` | The sole member of $\bigcap_q S_q$. |

</div>

When every question leaves several candidates and their intersection has size one, `complementary` measures what ambiguous observations add over unique matches. Frequency also selects that survivor. The sharper test is `conflict`. If three questions support A and a fourth excludes A, frequency can still recommend A. Read `conflict_frequency_to_intersection` for both wrong choices avoided and correct choices lost. The inference assumes a stable direct copy within the group. A value computed independently can fit the same observations.

All three rules and the earlier `conditional` control read the full prefix. A suggestion outside the independently reviewed pair counts as `other`, since only the two reviewed calls have outcome labels. The pilot reports matched suggestions on replay-sensitive cases. It requires the original traces because pair counts omit which alternatives appeared together.

**Full deployment.** Train the `witnesses` suite with this revision. Use the final `witnesses` checkpoint, the source replay with hints withheld, and the sealed cases. The order banks are fitted from the same training pool at the training barriers. Compatible saved traces can supply the pilot. Each deployment arm requires its published bank. For older checkpoints, pass the attempts for the banks actually published and use the corresponding judge arm labels.

```bash
for arm in identity consensus localized conditional pooled; do
  python -B experiment.py evaluate --root "$run_root" --arm teacher --resume "$checkpoint" \
    --split test --allow-test --operand-probe deployed --source-probe "$cases" \
    --witness-arm "$arm" --run || exit 1
done
python -B binding.py orderfinal --input "$identity_attempt" --against "$consensus_attempt" \
  --localized "$localized_attempt" --conditional "$conditional_attempt" --pooled "$pooled_attempt" \
  --source-replay "$source_replay_attempt" \
  --judge "$order_judge" --checkpoint "$checkpoint" \
  --output "$order_final_report" --run
```

Score the deployments together under the same arm labels used in the launch. Read full-split paired pass@1 with tool calls, measured tokens and elapsed time. Usage means use questions with observations in every arm for that metric and report missing counts. The deployment report counts joint changes in the realized parameter choice, the consumer predicate and whole-task success for each component contrast across reviewed questions, including unreached calls. The replay panel scores the same frozen prefixes for all banks alongside always taking the latest result. The `reversed_order` group contains families seen in one training order and encountered in the opposite order at test time. The balanced summary gives equal weight to both observed test orders within a family, then equal weight to each family represented in both orders. Its mean is null if none qualify. These strata describe naturally occurring orders. A causal effect of changing order would require executing both admissible orders from the same initial state.

### When should a frequent suggestion be withdrawn?

The `witnesses` run saves the surviving sources for each retained training question and group. At each checkpoint it publishes the three rules above alongside the pairwise `conditional` control. All four deployments share the actor, explicit links, training trajectories and call budget. The three group rules require the same ordered producers at inference and a value unique to the proposed source within that group. A checkpoint with only pair counts lacks the joint observations. Use complete traces for the pilot or train a new `witnesses` run for the four deployments.

Use the final checkpoint, sealed cases, and withheld replay from `orderfinal`. Reuse the `conditional` attempt from `orderfinal` if these inputs match. In that case omit `conditional` from the loop.

```bash
for arm in frequency intersection singleton conditional; do
  python -B experiment.py evaluate --root "$run_root" --arm teacher --resume "$checkpoint" \
    --split test --allow-test --operand-probe deployed --source-probe "$cases" \
    --witness-arm "$arm" --run || exit 1
done
```

Score the four answer exports in one `evocond_judge_manifest_v2` test manifest with the exact labels above. Set each attempt path to its completed evaluation directory. Set `match_judge` to the offline judge output directory.

```bash
python -B binding.py matchfinal --input "$frequency_attempt" --against "$intersection_attempt" \
  --singleton "$singleton_attempt" --conditional "$conditional_attempt" \
  --source-replay "$source_replay_attempt" --judge "$match_judge" --checkpoint "$checkpoint" \
  --output "$match_report" --run
```

Read full-split paired pass@1 and call counts first. Only the withheld prefixes determine membership in `outcomes_by_evidence`. On `complementary` cases compare intersection with singleton. Within `conflict`, the `withdrawn` subset isolates suggestions that frequency makes and intersection withholds. Count both rescues and regressions. Live executions can diverge. The report tracks the argument value, consumer predicate and task outcome together, retaining unreached calls and changed decisions. Only the fixed-prefix comparison scores source identity directly. An empty subgroup has no accuracy estimate.

### Evidence lookup before consumption

When two live sources leave a required operand ambiguous, ArgTrace can suggest a third evidence tool before the consumer. The tool must already be visible, have an execution-confirmed link into that slot, declare an isolated read-only computation, and accept required typed arguments grounded in the two producers' shared inputs. An episode offers at most one lookup. Both a lookup and the intended consumer must fit the remaining tool and turn budget. With tied values, a distinct lookup result supplies an alternative source. With distinct values, the lookup can corroborate one of them. The actor chooses whether to call the tool or use the evidence.

Reuse the same Dataflow checkpoint and independently sealed cases from the source substitution workflow. Each arm retains the deployed operand hints, semantic retrieval rule, token and turn limits, and hard tool cap set by `max_turns`. At the first eligible prefix, `control` records the opportunity silently, `reminder` identifies the ambiguous slot and suggests gathering evidence, `route` adds the exact lookup call, and `guided` can add a checked reference after the lookup. The lookup consumes an ordinary actor action. The paired report verifies the first prefix, tool order, and shadow plan across the supplied arms.

```bash
for arm in control reminder route guided; do
  python -B experiment.py evaluate --root "$run_root" --arm teacher --resume "$checkpoint" \
    --split validation --operand-probe deployed --source-probe "$cases" --source-lookup "$arm" --run || exit 1
done
python -B binding.py lookup --input "$control_attempt" --guided "$guided_attempt" \
  --reminder "$reminder_attempt" --route "$route_attempt" \
  --judge "$judge_output" --output "$lookup_report" --run
```

Score all completed answer exports with the existing judge manifest under the corresponding arm labels. Compare `route` with `reminder` for the value of the structure-selected call and `guided` with `route` for the additional checked reference. The report counts how often the checked reference actually changes the displayed hints. It pairs full-split pass@1, matched opportunities, and opportunities targeting the reviewed consumer and slot. For reviewed executions with unchanged surrounding arguments, it checks the actual consumer result against the sealed predicate, including outcomes reached with an unlabelled value. It reports calls, measured tokens and elapsed time, unavailable results, errors, and unreached consumers separately. Use the same frozen settings for the locked final test.

## License

Third-party components retain their original copyright notices and licenses.

<details>
<summary>Apache 2.0 license for the adapted SEARL and verl sources</summary>

```text

                                 Apache License
                           Version 2.0, January 2004
                        http://www.apache.org/licenses/

   TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION

   1. Definitions.

      "License" shall mean the terms and conditions for use, reproduction,
      and distribution as defined by Sections 1 through 9 of this document.

      "Licensor" shall mean the copyright owner or entity authorized by
      the copyright owner that is granting the License.

      "Legal Entity" shall mean the union of the acting entity and all
      other entities that control, are controlled by, or are under common
      control with that entity. For the purposes of this definition,
      "control" means (i) the power, direct or indirect, to cause the
      direction or management of such entity, whether by contract or
      otherwise, or (ii) ownership of fifty percent (50%) or more of the
      outstanding shares, or (iii) beneficial ownership of such entity.

      "You" (or "Your") shall mean an individual or Legal Entity
      exercising permissions granted by this License.

      "Source" form shall mean the preferred form for making modifications,
      including but not limited to software source code, documentation
      source, and configuration files.

      "Object" form shall mean any form resulting from mechanical
      transformation or translation of a Source form, including but
      not limited to compiled object code, generated documentation,
      and conversions to other media types.

      "Work" shall mean the work of authorship, whether in Source or
      Object form, made available under the License, as indicated by a
      copyright notice that is included in or attached to the work
      (an example is provided in the Appendix below).

      "Derivative Works" shall mean any work, whether in Source or Object
      form, that is based on (or derived from) the Work and for which the
      editorial revisions, annotations, elaborations, or other modifications
      represent, as a whole, an original work of authorship. For the purposes
      of this License, Derivative Works shall not include works that remain
      separable from, or merely link (or bind by name) to the interfaces of,
      the Work and Derivative Works thereof.

      "Contribution" shall mean any work of authorship, including
      the original version of the Work and any modifications or additions
      to that Work or Derivative Works thereof, that is intentionally
      submitted to Licensor for inclusion in the Work by the copyright owner
      or by an individual or Legal Entity authorized to submit on behalf of
      the copyright owner. For the purposes of this definition, "submitted"
      means any form of electronic, verbal, or written communication sent
      to the Licensor or its representatives, including but not limited to
      communication on electronic mailing lists, source code control systems,
      and issue tracking systems that are managed by, or on behalf of, the
      Licensor for the purpose of discussing and improving the Work, but
      excluding communication that is conspicuously marked or otherwise
      designated in writing by the copyright owner as "Not a Contribution."

      "Contributor" shall mean Licensor and any individual or Legal Entity
      on behalf of whom a Contribution has been received by Licensor and
      subsequently incorporated within the Work.

   2. Grant of Copyright License. Subject to the terms and conditions of
      this License, each Contributor hereby grants to You a perpetual,
      worldwide, non-exclusive, no-charge, royalty-free, irrevocable
      copyright license to reproduce, prepare Derivative Works of,
      publicly display, publicly perform, sublicense, and distribute the
      Work and such Derivative Works in Source or Object form.

   3. Grant of Patent License. Subject to the terms and conditions of
      this License, each Contributor hereby grants to You a perpetual,
      worldwide, non-exclusive, no-charge, royalty-free, irrevocable
      (except as stated in this section) patent license to make, have made,
      use, offer to sell, sell, import, and otherwise transfer the Work,
      where such license applies only to those patent claims licensable
      by such Contributor that are necessarily infringed by their
      Contribution(s) alone or by combination of their Contribution(s)
      with the Work to which such Contribution(s) was submitted. If You
      institute patent litigation against any entity (including a
      cross-claim or counterclaim in a lawsuit) alleging that the Work
      or a Contribution incorporated within the Work constitutes direct
      or contributory patent infringement, then any patent licenses
      granted to You under this License for that Work shall terminate
      as of the date such litigation is filed.

   4. Redistribution. You may reproduce and distribute copies of the
      Work or Derivative Works thereof in any medium, with or without
      modifications, and in Source or Object form, provided that You
      meet the following conditions:

      (a) You must give any other recipients of the Work or
          Derivative Works a copy of this License; and

      (b) You must cause any modified files to carry prominent notices
          stating that You changed the files; and

      (c) You must retain, in the Source form of any Derivative Works
          that You distribute, all copyright, patent, trademark, and
          attribution notices from the Source form of the Work,
          excluding those notices that do not pertain to any part of
          the Derivative Works; and

      (d) If the Work includes a "NOTICE" text file as part of its
          distribution, then any Derivative Works that You distribute must
          include a readable copy of the attribution notices contained
          within such NOTICE file, excluding those notices that do not
          pertain to any part of the Derivative Works, in at least one
          of the following places: within a NOTICE text file distributed
          as part of the Derivative Works; within the Source form or
          documentation, if provided along with the Derivative Works; or,
          within a display generated by the Derivative Works, if and
          wherever such third-party notices normally appear. The contents
          of the NOTICE file are for informational purposes only and
          do not modify the License. You may add Your own attribution
          notices within Derivative Works that You distribute, alongside
          or as an addendum to the NOTICE text from the Work, provided
          that such additional attribution notices cannot be construed
          as modifying the License.

      You may add Your own copyright statement to Your modifications and
      may provide additional or different license terms and conditions
      for use, reproduction, or distribution of Your modifications, or
      for any such Derivative Works as a whole, provided Your use,
      reproduction, and distribution of the Work otherwise complies with
      the conditions stated in this License.

   5. Submission of Contributions. Unless You explicitly state otherwise,
      any Contribution intentionally submitted for inclusion in the Work
      by You to the Licensor shall be under the terms and conditions of
      this License, without any additional terms or conditions.
      Notwithstanding the above, nothing herein shall supersede or modify
      the terms of any separate license agreement you may have executed
      with Licensor regarding such Contributions.

   6. Trademarks. This License does not grant permission to use the trade
      names, trademarks, service marks, or product names of the Licensor,
      except as required for reasonable and customary use in describing the
      origin of the Work and reproducing the content of the NOTICE file.

   7. Disclaimer of Warranty. Unless required by applicable law or
      agreed to in writing, Licensor provides the Work (and each
      Contributor provides its Contributions) on an "AS IS" BASIS,
      WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or
      implied, including, without limitation, any warranties or conditions
      of TITLE, NON-INFRINGEMENT, MERCHANTABILITY, or FITNESS FOR A
      PARTICULAR PURPOSE. You are solely responsible for determining the
      appropriateness of using or redistributing the Work and assume any
      risks associated with Your exercise of permissions under this License.

   8. Limitation of Liability. In no event and under no legal theory,
      whether in tort (including negligence), contract, or otherwise,
      unless required by applicable law (such as deliberate and grossly
      negligent acts) or agreed to in writing, shall any Contributor be
      liable to You for damages, including any direct, indirect, special,
      incidental, or consequential damages of any character arising as a
      result of this License or out of the use or inability to use the
      Work (including but not limited to damages for loss of goodwill,
      work stoppage, computer failure or malfunction, or any and all
      other commercial damages or losses), even if such Contributor
      has been advised of the possibility of such damages.

   9. Accepting Warranty or Additional Liability. While redistributing
      the Work or Derivative Works thereof, You may choose to offer,
      and charge a fee for, acceptance of support, warranty, indemnity,
      or other liability obligations and/or rights consistent with this
      License. However, in accepting such obligations, You may act only
      on Your own behalf and on Your sole responsibility, not on behalf
      of any other Contributor, and only if You agree to indemnify,
      defend, and hold each Contributor harmless for any liability
      incurred by, or claims asserted against, such Contributor by reason
      of your accepting any such warranty or additional liability.

   END OF TERMS AND CONDITIONS

   APPENDIX: How to apply the Apache License to your work.

      To apply the Apache License to your work, attach the following
      boilerplate notice, with the fields enclosed by brackets "[]"
      replaced with your own identifying information. (Don't include
      the brackets!)  The text should be enclosed in the appropriate
      comment syntax for the file format. We also recommend that a
      file or class name and description of purpose be included on the
      same "printed page" as the copyright notice for easier
      identification within third-party archives.

   Copyright [yyyy] [name of copyright owner]

   Licensed under the Apache License, Version 2.0 (the "License");
   you may not use this file except in compliance with the License.
   You may obtain a copy of the License at

       http://www.apache.org/licenses/LICENSE-2.0

   Unless required by applicable law or agreed to in writing, software
   distributed under the License is distributed on an "AS IS" BASIS,
   WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
   See the License for the specific language governing permissions and
   limitations under the License.
```

</details>
