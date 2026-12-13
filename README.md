
# 🚀 Talent Market Scout Agent
### AI-Powered Talent Market Research & Hiring Intelligence

Talent Market Scout is a human-in-the-loop AI agent designed to transform a simple hiring requirement into an evidence-backed talent market intelligence report.

Built using **LangGraph, LangChain, Python, and LLMs**, the system helps recruiters and hiring teams understand the job market by analysing real job postings, identifying in-demand skills, estimating salary trends, and evaluating hiring difficulty.

Instead of manually researching multiple job portals, users can simply enter a job role and location, such as **"Data Analyst, Bangalore"**, and receive a structured market research report.

---

## 💡 Problem Statement

Recruiters often struggle to understand the talent market before starting a hiring process.

Some common challenges include:

- Understanding the availability of job opportunities for a particular role.
- Identifying the most demanded technical and professional skills.
- Analysing salary trends across different job postings.
- Understanding employer hiring patterns.
- Evaluating how competitive or difficult a position may be to fill.
- Spending significant time manually collecting and analysing job-market data.

## 🎯 Our Solution

Talent Market Scout automates this research process using an AI-powered multi-step agent workflow.

The system:
1. Understands the user's hiring requirements.
2. Identifies missing or ambiguous information and asks clarification questions.
3. Generates an intelligent job-search plan.
4. Retrieves job postings using the Adzuna Jobs API.
5. Analyses job descriptions to identify important skills and hiring trends.
6. Calculates salary statistics and market insights using deterministic Python logic.
7. Generates an evidence-backed talent market report in JSON and Markdown formats.

The result is a structured report that helps hiring teams make more informed recruitment decisions.

---

## ✨ Key Features

### 🤖 AI-Powered Agent Workflow
- Built using LangGraph StateGraph.
- Uses LangChain tools for external job-search integration.
- Maintains typed and structured workflow state.
- Supports conditional routing and intelligent decision-making.

### 🙋 Human-in-the-Loop Interaction
- Automatically detects ambiguous hiring requests.
- Asks relevant follow-up questions.
- Supports pause and resume using LangGraph `interrupt()` and `Command(resume=...)`.
- Provides an optional search-plan approval step.

### 🔍 Intelligent Job Search
- Integrates with the Adzuna Jobs API.
- Searches job postings based on role and location.
- Supports multiple job-title variations.
- Automatically broadens searches when insufficient relevant postings are found.
- Removes duplicate job postings.

### 📊 Talent Market Analytics
- Calculates total and relevant job-posting counts.
- Identifies frequently requested skills.
- Analyses employer hiring patterns.
- Calculates median salary and salary quartiles.
- Evaluates hiring-market competitiveness.
- Provides confidence levels based on supporting evidence.

### ⚡ Parallel Processing
- Uses LangGraph's Send API for parallel analysis.
- Splits large datasets into smaller batches.
- Processes batches independently.
- Combines results into a consolidated market analysis.

### 🛡️ Reliable AI Responses
- Uses Pydantic for structured outputs.
- Implements retry mechanisms for API failures.
- Supports fallback LLM providers.
- Validates generated insights against computed facts.
- Supports deterministic fallback analysis when LLM responses fail.

### 🌐 Interactive Web Interface
- Built with Streamlit.
- Modern dark violet and cyan theme.
- Responsive interface for different screen sizes.
- Interactive workflow for clarification and approval.
- Includes a 3D animated hero section.

### 🧪 Offline Demo Mode
- Supports synthetic job-posting data.
- Allows users to explore the complete workflow without API credentials.
- Useful for testing and demonstrating agent functionality.

---

## 🛠️ Technology Stack

| Category | Technologies |
|---|---|
| Programming Language | Python |
| Agent Framework | LangGraph |
| LLM Integration | LangChain |
| Data Validation | Pydantic |
| Job Data Source | Adzuna Jobs API |
| LLM Providers | Anthropic, OpenAI, Google |
| Frontend | Streamlit |
| Testing | Pytest |
| Data Processing | Python |
| Workflow Management | LangGraph StateGraph |

---

## 🏗️ System Architecture

The application follows a multi-step agent architecture.

```mermaid
flowchart TD
    A([User Request]) --> B[Intake]
    B --> C[Assess Request]
    C -->|Ambiguous| D[Ask Clarifying Questions]
    D --> C
    C -->|Clear| E[Generate Search Plan]
    E --> F{Approval Required?}
    F -->|Yes| G[Human Approval]
    F -->|No| H[Fetch Job Postings]
    G --> H
    H --> I{Enough Relevant Data?}
    I -->|No| J[Broaden Search]
    J --> H
    I -->|Yes| K[Parallel Job Analysis]
    I -->|No Postings| L[Merge Available Results]
    K --> L
    L --> M[Calculate Market Insights]
    M --> N[Generate Talent Market Brief]
    N --> O[JSON and Markdown Output]
    O --> P([End])
```

### Workflow Explanation

| Stage | Description |
|---|---|
| Intake | Validates the hiring request and loads saved preferences. |
| Assess Request | Determines whether the role and location are sufficiently clear. |
| Clarification | Asks follow-up questions when required. |
| Search Planning | Generates a structured job-search strategy. |
| Plan Approval | Allows users to approve or modify the search plan. |
| Fetch Postings | Retrieves job postings through the Adzuna API. |
| Broaden Search | Expands search criteria if relevant results are insufficient. |
| Parallel Analysis | Extracts skills and evaluates job relevance in batches. |
| Merge Analysis | Combines results and calculates market statistics. |
| Generate Brief | Produces the final structured talent market report. |
| Finalize | Saves relevant user preferences and completes the workflow. |

---

## 🧠 How AI and Deterministic Logic Work Together

An important design decision in this project is separating AI-generated reasoning from numerical calculations.

**LLM Responsibilities:**
- Understanding natural-language hiring requests.
- Detecting ambiguity.
- Generating search strategies.
- Selecting job-search tool calls.
- Extracting skills from job descriptions.
- Generating recommendations and market summaries.

**Python Responsibilities:**
- Calculating job-posting counts.
- Removing duplicate postings.
- Computing salary statistics.
- Counting skill frequencies.
- Calculating employer shares.
- Assigning evidence-based confidence levels.
- Validating numerical claims in generated reports.

This separation reduces unsupported numerical claims and makes the generated market insights more transparent and traceable.

---

## 📁 Project Structure

```text
Talent-Market-Scout/
│
├── talent_scout/
│   ├── state.py
│   ├── schemas.py
│   ├── nodes.py
│   ├── graph.py
│   ├── tools.py
│   ├── llm.py
│   ├── analysis.py
│   ├── prompts.py
│   ├── memory.py
│   ├── render.py
│   ├── runner.py
│   ├── cli.py
│   ├── mock.py
│   └── config.py
│
├── scripts/
│   └── run_samples.py
│
├── tests/
│
├── samples/
│
├── app.py
├── requirements.txt
├── .env.example
├── WRITEUP.md
├── DEMO_SCRIPT.md
└── README.md
```

---

## ⚙️ Installation and Setup

### 1. Clone the Repository

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd <YOUR_REPOSITORY_DIRECTORY>
```

### 2. Create a Virtual Environment

```bash
python -m venv .venv
```

Activate it:

**Windows:**
```bash
.venv\Scripts\activate
```

**Linux / macOS:**
```bash
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create your environment configuration file:

```bash
cp .env.example .env
```

Add your API credentials:

```env
LLM_PROVIDER=anthropic
LLM_MODEL=your-model-name

ADZUNA_APP_ID=your-adzuna-app-id
ADZUNA_APP_KEY=your-adzuna-app-key

FALLBACK_MODEL=your-fallback-model-name
```

You can use one of the supported LLM providers:

- Anthropic
- OpenAI
- Google

Get your Adzuna API credentials from:

https://developer.adzuna.com/

**Important:** Never commit your `.env` file or expose API keys in your public repository.

---

## ▶️ Running the Application

### Option 1: Command-Line Interface

Run a clear hiring request:

```bash
python -m talent_scout.cli "Data Analyst" "Bangalore"
```

Run an ambiguous request:

```bash
python -m talent_scout.cli "Engineer" "Texas"
```

Enable the optional human approval step:

```bash
python -m talent_scout.cli "Data Analyst" "Pune" --approve-plan
```

### Option 2: Streamlit Web Application

Start the web application:

```bash
streamlit run app.py
```

Open the local URL displayed in your terminal.

### Option 3: Offline Demo Mode

Run the application without external API credentials:

```bash
python -m talent_scout.cli "Data Analyst" "Bangalore" --mock
```

Mock mode uses synthetic job postings and simulated LLM behavior. Its results are intended for demonstration and testing, not real market analysis.

### Option 4: Generate Sample Reports

```bash
python scripts/run_samples.py
```

For synthetic sample reports:

```bash
python scripts/run_samples.py --mock
```

---

## 📈 Generated Market Intelligence Report

The system generates structured JSON and Markdown reports containing:

- Job market overview.
- Total and relevant job-posting counts.
- Salary statistics.
- Most demanded skills.
- Employer hiring patterns.
- Market insights and recommendations.
- Hiring outlook.
- Confidence levels.
- Data limitations and execution notes.

### Confidence Classification

| Confidence | Supporting Postings |
|---|---|
| High | 30+ |
| Medium | 10–29 |
| Low | Fewer than 10 |

Confidence levels help users understand how much evidence supports each market insight.

### Hiring Outlook

The system classifies the hiring outlook into three categories:

- **Favourable:** Positive demand-side hiring signals.
- **Competitive:** A more competitive hiring environment.
- **Hard to Fill:** High demand with limited evidence of available talent supply.

These classifications are based on demand-side posting signals, not measured candidate availability or actual time-to-hire.

---

## 🧪 Testing

The project includes an offline test suite covering graph execution, analysis, tool behavior, and UI functionality.

Run tests using:

```bash
pytest
```

The project snapshot includes 64 offline tests using mocked dependencies, so live API credentials are not required for the test suite.

---

## 🚀 Deployment

The Streamlit application can be deployed using Streamlit Community Cloud.

General deployment steps:

1. Push the repository to GitHub.
2. Open Streamlit Community Cloud.
3. Connect your GitHub repository.
4. Select `app.py` as the application entry point.
5. Configure API credentials using Streamlit Secrets.
6. Deploy the application.

**Note:** The supplied project snapshot has not yet been deployed. Persistent storage and shared checkpointing should be configured before using the application in a multi-user production environment.

---

## ⚠️ Current Limitations

- Adzuna may return truncated job descriptions, which can affect skill extraction.
- Salary analysis is limited to postings that disclose compensation.
- Currency conversion is not currently supported.
- Remote and on-site preferences are not applied as search filters.
- Hiring outlook is based on demand-side signals rather than actual candidate-supply data.
- Some unusual job titles may be missed by relevance heuristics.
- Current checkpointing and preference storage are single-process.
- Live API evaluation and prompt tuning are still required.

---

## 🔮 Future Enhancements

- Integrate additional job portals and recruitment data sources.
- Improve job-description extraction and skill classification.
- Introduce advanced salary benchmarking.
- Add geographical talent-market comparisons.
- Implement persistent database-backed memory and checkpointing.
- Add interactive visual analytics and market trend dashboards.
- Deploy a scalable multi-user production version.

---

## 🎯 Project Objective

The ultimate goal of Talent Market Scout is to make recruitment research faster, more transparent, and more data-driven.

By combining autonomous AI agents, human feedback, real job-market data, parallel processing, and deterministic analytics, the platform transforms unstructured job postings into actionable hiring intelligence.

---

## 👩‍💻 Author

**Kajal Singh**

Final-Year B.Tech Student | Electronics & Communication Engineering

National Institute of Technology, Patna

---

## ⭐ Support

If you find this project interesting, consider giving the repository a ⭐ on GitHub.

**Built with ❤️ using Python, LangGraph, LangChain, Pydantic, and Streamlit.**
