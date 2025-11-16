# Credit Card Statement Analyzer

A Strands agent that processes credit card statement PDFs and extracts expense details using Claude Sonnet 4.5.

## Features

- Processes multiple credit card statement PDFs
- Extracts transaction details: category, amount, timestamp, description
- Uses Claude Sonnet 4.5 via AWS Bedrock for intelligent parsing
- Outputs results as CSV to console

## Setup

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Configure AWS credentials (uses default AWS credential chain):
```bash
aws configure
# Or set AWS_PROFILE, AWS_REGION environment variables
```

3. Create a `statements` directory and add your PDF files:
```bash
mkdir statements
# Copy your credit card statement PDFs to this directory
```

## Usage

Run the analyzer:
```bash
python credit_card_analyzer.py
```

The script will:
- Process all PDF files in the `statements/` directory
- Extract expense details from each statement
- Print results as CSV to the console

## Output Format

```
Credit Card,Category,Amount,Timestamp,Merchant
Chase Sapphire,Groceries,125.50,2024-01-15,Whole Foods Market
Chase Sapphire,Dining,45.00,2024-01-16,Local Restaurant
...
```

## Customization

- Modify the `card_name` extraction logic in `main()` to match your filename convention
- Adjust the prompt in `process_credit_card_statement()` to customize extraction behavior
- Change the model by updating the `model_id` parameter
