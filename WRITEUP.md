### 1. Project Overview

Talent Market Scout is a human-in-the-loop AI agent designed to transform hiring requirements into evidence-backed talent market intelligence.

A user can provide a simple hiring request, such as:

- Data Analyst, Bangalore
- Software Engineer, Texas
- Python Developer, Pune

The system analyses the request, retrieves relevant job postings through the Adzuna Jobs API, extracts in-demand skills, calculates salary statistics, evaluates hiring-market signals, and generates a structured talent market brief in JSON and Markdown formats.

The project is built using **LangGraph, LangChain, Python, and Pydantic**, with Streamlit providing the interactive web interface.

The primary engineering objective is to combine LLM-based reasoning with deterministic data analysis so that generated market insights remain traceable to actual job-posting evidence.

---

### 2. Architecture and State Management

The application is implemented as an explicit LangGraph `StateGraph` using a typed `ScoutState` (`TypedDict`).

Instead of implementing the entire workflow inside a single LLM prompt, each stage is represented as a separate graph node with clearly defined responsibilities.

#### 2.1 State Organization

The graph state is organized into five major groups:

| State Group | Important Fields | Purpose |
|---|---|---|
| Request | `request` | Stores the user's hiring requirements. |
| Clarification | `clarify_rounds`, `pending_questions`, `qa` | Tracks clarification rounds, questions, and user responses. |
| Search | `plan`, `plan_history`, `postings`, `retries` | Maintains search plans, retrieved postings, and retry information. |
| Analysis | `batch_results`, `analysis` | Stores parallel analysis results and consolidated metrics. |
| Output | `brief`, `brief_markdown` | Stores the final structured and Markdown reports. |

The `batch_results` field uses an append reducer so that results from parallel execution branches can be safely combined.

The `postings` field maintains a de-duplicated pool that grows across search retries rather than replacing previously retrieved results.

#### 2.2 Conditional Routing

Both major workflow decisions are implemented as conditional graph edges rather than being hidden inside prompts.

**Decision 1: Is the hiring request clear?**

- If the request is sufficiently clear, execution moves to `plan_search`.
- If important information is missing, execution moves to `clarify`.

**Decision 2: Are there enough relevant job postings?**

- If sufficient postings are available, execution proceeds to analysis.
- If the results are insufficient, execution moves to `broaden`.
- Search broadening is limited to a maximum of two retries.

This graph-based approach makes the workflow explicit, testable, and easier to debug.

---

### 3. System Workflow

The complete workflow consists of the following stages:

1. **Intake:** Receives and validates the user's hiring request.
2. **Request Assessment:** Uses an LLM to determine whether the request is sufficiently clear.
3. **Clarification:** Requests additional information when necessary.
4. **Search Planning:** Generates a structured search plan containing job-title variations, location, country, date window, and search target.
5. **Plan Approval:** Optionally pauses execution to let the user approve or modify the proposed search plan.
6. **Job Retrieval:** Uses the Adzuna API through the LangChain `search_jobs` tool.
7. **Search Broadening:** Expands search parameters if insufficient relevant postings are retrieved.
8. **Parallel Analysis:** Extracts skills and evaluates posting relevance.
9. **Result Merging:** Combines analysis results and calculates market statistics.
10. **Brief Generation:** Generates the final evidence-backed report.
11. **Finalization:** Saves relevant preferences and completes execution.

---

### 4. Division of Labour: LLM Reasoning vs Deterministic Computation

One of the most important architectural decisions is separating language-based reasoning from numerical computation.

The LLM is responsible for tasks that require semantic understanding, while Python code performs quantitative calculations.

#### 4.1 LLM Responsibilities

The language model handles:

- Understanding natural-language hiring requirements.
- Detecting ambiguous or incomplete requests.
- Generating structured search plans.
- Selecting job-search tool calls and deciding when to page.
- Extracting skills from unstructured job descriptions.
- Generating market insights and hiring recommendations.
- Producing the narrative portion of the final report.

#### 4.2 Deterministic Python Responsibilities

Python code calculates:

- Total and relevant job-posting counts.
- Posting recency.
- Employer-level statistics.
- Median and quartile salary values.
- Skill frequencies.
- Salary disclosure percentages.
- Confidence levels.
- Evidence-linked facts used in the final report.

This separation is intentional.

An LLM may generate a convincing explanation, but it should not independently invent market statistics.

#### 4.3 Evidence-Backed Generation

Each generated insight references a computed fact through a `fact_id`.

Before accepting the final narrative, the system checks whether its numerical claims are supported by the available computed facts.

If unsupported numbers are detected, the narrative is rejected and regenerated.

This mechanism helps ensure that numerical claims in the final report remain grounded in the retrieved job-posting data.

---

### 5. Intelligent Tool Calling

The system integrates the Adzuna Jobs API through a LangChain tool named `search_jobs`.

Rather than hardcoding every search query, the LLM is bound to the search tool and decides:

- Which job-title variations to search.
- Which queries are relevant.
- When additional pages should be retrieved.

The implementation also includes safeguards:

- The country is constrained to the generated search plan.
- Tool results are summarized before being returned to the model.
- Full API payloads are not unnecessarily passed back into the LLM context.
- If the model does not make any tool calls, the system falls back to executing the search plan directly.

This approach combines flexible tool selection with deterministic execution safeguards.

---

### 6. Human-in-the-Loop Architecture

Human interaction is an important part of the system.

The agent supports two separate approval points.

#### 6.1 Clarification Using `interrupt()`

When a request is ambiguous, the `clarify` node calls:

`interrupt({"questions": questions})`

The graph pauses and waits for the user's response.

The workflow uses:

- LangGraph `MemorySaver` as the checkpointer.
- A `thread_id` to identify the paused execution.
- `Command(resume=answers)` to continue the same execution.

When the graph resumes, the node executes again from its beginning, and `interrupt()` returns the submitted answers.

Therefore, side effects are deliberately kept below the interrupt point so that they are not accidentally repeated during resumption.

The user's answers are appended to the `qa` state, and the request is assessed again.

The clarification process is limited to two rounds. If the request remains unclear, the system records unresolved details as assumptions rather than keeping the user trapped in an endless clarification loop.

#### 6.2 Search Plan Approval

The second optional human interaction allows users to review the proposed search plan before any external API request is made.

Users can approve or edit the plan.

This provides greater transparency and control over what the agent searches for.

#### 6.3 Testing Human Interaction

Tests verify that:

- The graph actually pauses at the clarification node.
- The postings pool remains empty before retrieval.
- The workflow resumes correctly using the same thread.
- User responses are incorporated into the graph state.
- The Streamlit interface supports both interaction points.



---

### 7. Parallel Processing and Scalability

Analysing a large number of job postings sequentially can increase execution time and consume unnecessary resources.

To address this, the project uses LangGraph's `Send` API for parallel analysis.

#### Implementation

- When the retrieved dataset contains more than 200 postings, it is divided into batches of 100.
- Each batch is processed independently.
- The LLM extracts relevant skills and determines posting relevance.
- Parallel branches return their results through the append reducer.
- The `merge_analysis` node combines the results deterministically.

This architecture improves processing efficiency while keeping the final aggregation logic consistent.

---

### 8. Data Processing and Analytical Methodology

The system applies specific data-handling rules to improve the reliability of market insights.

#### 8.1 Salary Analysis

Only explicitly disclosed salaries are included in salary calculations. Adzuna's predicted salary values are excluded.

The processing logic:

1. Identifies salary information in job postings.
2. Converts hourly, daily, and monthly salaries into annual values.
3. Uses textual hints and magnitude-based heuristics to interpret salary periods.
4. Calculates median salary and quartiles.
5. Removes extreme values beyond three times the interquartile range from the quartiles.
6. Reports the percentage of postings that disclose salary information.

Salary values are reported in the market's currency without automatic currency conversion.

#### 8.2 Skill Extraction and Normalization

The system extracts technical and professional skills from job descriptions.

To avoid duplicate counting:

- Each skill is counted only once per posting.
- Common spelling variations are normalized.
- An alias table merges equivalent skill names.

For example:

- Postgres
- PostgreSQL
- psql

These are treated as the same skill category.

#### 8.3 Job Posting De-duplication

Duplicate postings are identified using:

1. Job posting ID.
2. A fingerprint based on job title, employer, location, and description.

This reduces the possibility of counting the same job multiple times during search broadening.

#### 8.4 Confidence Classification

Every insight receives a confidence level based on the number of supporting job postings.

| Confidence | Evidence |
|---|---|
| High | 30 or more postings |
| Medium | 10–29 postings |
| Low | Fewer than 10 postings |

Confidence may be downgraded when the overall sample is small, insufficient data is available, or salary variation is unusually high.

The purpose is to communicate the strength of the available evidence rather than present every finding with equal certainty.

---

### 9. Failure Handling and Reliability

The system is designed to handle failures without unnecessarily terminating the entire workflow.

#### 9.1 External API Failures

Adzuna API failures such as HTTP 429, server errors, and timeouts are handled using retries with backoff.

The implementation also respects the `Retry-After` header when available.

Failures are represented as data within the workflow instead of allowing every API error to crash graph execution.

#### 9.2 Malformed LLM Responses

Structured LLM responses are validated using Pydantic.

If a response is malformed:

1. The system retries the model call.
2. The validation error is provided as feedback.
3. The configured fallback model is attempted.
4. If generation still fails, a deterministic fallback brief is produced.

#### 9.3 Parallel Batch Failures

If a skill-extraction batch fails, the system splits the batch into smaller parts and retries processing.

This helps isolate problematic inputs without losing the entire analysis.

#### 9.4 Empty Search Results

Even when the API returns no postings or the search fails, the system attempts to generate a valid report containing relevant warnings and limitations.

This ensures that the user receives a meaningful response instead of an unexpected application failure.

---

### 10. Long-Term Memory

The project includes a Store-based memory mechanism for retaining useful user preferences.

The system saves preferences such as:

- Preferred country.
- Preferred currency.

These preferences can be loaded during subsequent requests to improve the initial search configuration.

The current implementation uses a JSON-backed memory file and LangGraph's `MemorySaver` checkpointer.

This is suitable for the current development setup but should be replaced with persistent shared storage for production use.

---

### 11. Testing and Engineering Decisions

The project includes an offline test suite covering important workflow and data-processing behaviors.

The supplied project snapshot contains 64 offline tests.

Major testing areas include:

- StateGraph execution.
- Conditional routing.
- Clarification interruption and resumption.
- Search broadening and retry limits.
- Tool integration and API failure handling.
- Salary normalization and statistical calculations.
- Skill extraction and normalization.
- Duplicate posting detection.
- Structured report generation.
- Streamlit interaction flows.

#### A Real Bug Identified During Testing

One important issue occurred in the memory integration.

Under `from __future__ import annotations`, using the annotation:

`BaseStore | None`

prevented LangGraph from correctly injecting the Store in the affected configuration.

As a result, the memory functionality silently failed to work as expected.

The issue was fixed by changing the annotation to:

`Optional[BaseStore]`

A dedicated test was added to prevent the same regression in future changes.

This highlighted the importance of testing framework integration behavior instead of relying only on successful application execution.

---

### 12. Known Limitations and Honest Assessment

The current implementation has several limitations that should be considered before using it for real recruitment decisions.

**1. No live API validation yet**

The workflow has been developed and tested using mocked services and synthetic job postings. Real-world prompt behavior, particularly skill extraction and hiring-outlook generation, still requires validation and tuning.

The shipped sample reports are mock-generated and explicitly labelled.

**2. Demand-side hiring outlook**

Adzuna provides job-posting information but does not provide direct candidate-supply statistics.

Therefore, the hiring outlook is an estimate based on demand-side signals rather than a measured assessment of candidate availability or time-to-hire.

**3. Incomplete skill extraction**

Adzuna returns truncated job-description snippets. Skills mentioned later in the original job description may therefore be missed, resulting in understated skill frequencies.

**4. Imperfect relevance detection**

The search-broadening decision uses title-token heuristics. Unusual job titles may be missed, and the current heuristic does not distinguish seniority levels.

An LLM-based relevance assessment partly compensates for this limitation after retrieval.

**5. De-duplication trade-offs**

A repost with modified description text may be counted as a separate posting, while two genuinely different openings with identical text may be merged.

**6. Missing remote-work filtering and currency conversion**

Remote/on-site preferences are not currently applied as search filters, and salary conversion between currencies is not implemented.

These limitations are disclosed rather than hidden in the generated report.

**7. Persistence limitations**

The current `MemorySaver` checkpointer and JSON-backed memory are single-process solutions. They are not sufficient for reliable multi-instance, multi-user production deployment.

---

### 13. Future Improvements

The next development phase will focus on improving real-world accuracy, scalability, and observability.

| Area | Planned Improvement |
|---|---|
| Live Evaluation | Run the agent against real job postings and tune prompts. |
| Skill Extraction | Build a labelled dataset and measure precision and recall. |
| Job Data | Fetch complete job descriptions where API access and terms permit. |
| Talent Supply | Integrate an additional data source to provide supply-side signals. |
| Salary Analysis | Introduce currency conversion using dated exchange rates. |
| Persistence | Replace in-memory checkpointing and JSON storage with PostgreSQL-backed persistence. |
| Observability | Integrate LangSmith tracing for workflow monitoring and debugging. |
| Cost Management | Add per-run LLM token usage and cost reporting. |
| Analytics | Introduce more detailed market comparison dashboards. |

#### Evaluation Strategy

A particularly important next step is creating a small labelled evaluation dataset containing job postings with manually extracted skills.

The system's skill extraction results can then be compared with the labelled data to measure:

- Precision: How many extracted skills are correct?
- Recall: How many actual skills were successfully identified?
- F1-score: How well precision and recall are balanced?

This will provide a measurable way to improve extraction quality instead of relying only on subjective evaluation.

---

### 14. Conclusion

Talent Market Scout demonstrates how AI agents can be designed to solve a practical recruitment research problem using structured workflows, external tools, human feedback, and deterministic analytics.

The key engineering contribution is not simply generating text using an LLM. It is building a controlled agent workflow in which:

- LangGraph manages execution and conditional routing.
- LangChain enables model-driven external tool usage.
- Human-in-the-loop interactions provide control and clarification.
- Parallel processing supports larger datasets.
- Python performs quantitative calculations.
- Pydantic validates structured outputs.
- Evidence validation helps prevent unsupported numerical claims.

Although the current version still requires live-data evaluation and production-level persistence, its architecture provides a foundation for developing a more reliable and scalable talent market intelligence platform.

**The ultimate objective is to make recruitment research more efficient, transparent, and evidence-driven.**

---

## Author

**Kajal Singh**  
B.Tech – Electronics & Communication Engineering  
National Institute of Technology, Patna

**Project:** Talent Market Scout Agent  
**Core Technologies:** Python | LangGraph | LangChain | Pydantic | Streamlit | Adzuna API
