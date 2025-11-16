import os
import csv
import json
import sys
from pathlib import Path
from typing import List, Dict
from datetime import datetime
from strands.agent import Agent
from strands.models.bedrock import BedrockModel

def extract_text_from_pdf(pdf_path: str) -> str:
    """Extract text content from a PDF file using multiple methods."""
    text = ""
    
    # Try PyMuPDF (fitz) first - more robust
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(pdf_path)
        for page in doc:
            text += page.get_text()
        doc.close()
        return text
    except Exception:
        pass
    
    # Fallback to PyPDF2
    try:
        from PyPDF2 import PdfReader
        reader = PdfReader(pdf_path)
        for page in reader.pages:
            text += page.extract_text()
        return text
    except Exception as e:
        raise Exception(f"Failed to extract text from PDF: {e}")

def extract_text_from_csv(csv_path: str) -> str:
    """Extract text content from a CSV file."""
    text = "Credit Card Statement (CSV Format):\n\n"
    
    try:
        with open(csv_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            
            # Add header
            if rows:
                text += "Columns: " + ", ".join(rows[0].keys()) + "\n\n"
            
            # Add all rows
            for idx, row in enumerate(rows, 1):
                text += f"Transaction {idx}:\n"
                for key, value in row.items():
                    text += f"  {key}: {value}\n"
                text += "\n"
        
        return text
    except Exception as e:
        raise Exception(f"Failed to extract text from CSV: {e}")

def get_existing_credit_cards() -> List[str]:
    """Get list of existing credit card names from all_transactions.csv."""
    output_file = "all_transactions.csv"
    if not os.path.exists(output_file):
        return []
    
    try:
        with open(output_file, 'r', newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            cards = set()
            for row in reader:
                card = row.get('credit_card', '').strip()
                if card:
                    cards.add(card)
            return sorted(list(cards))
    except Exception:
        return []

def prompt_for_credit_card_name(suggested_name: str, existing_cards: List[str]) -> str:
    """Prompt user to confirm or select credit card name."""
    try:
        import inquirer
        
        choices = []
        
        # Add suggested name if available
        if suggested_name and suggested_name.strip():
            choices.append(f"Use detected: {suggested_name}")
        
        # Add existing cards
        if existing_cards:
            choices.append("---")
            for card in existing_cards:
                choices.append(f"Existing: {card}")
        
        # Add option to enter new name
        choices.append("---")
        choices.append("Enter new credit card name")
        
        questions = [
            inquirer.List(
                'card_choice',
                message=f"Credit card name unclear. Please select",
                choices=choices,
            ),
        ]
        
        answer = inquirer.prompt(questions)
        
        if not answer:
            return suggested_name or "Unknown Card"
        
        choice = answer['card_choice']
        
        if choice == "Enter new credit card name":
            new_name = input("Enter credit card name: ").strip()
            return new_name if new_name else suggested_name or "Unknown Card"
        elif choice.startswith("Use detected: "):
            return choice.replace("Use detected: ", "")
        elif choice.startswith("Existing: "):
            return choice.replace("Existing: ", "")
        else:
            return suggested_name or "Unknown Card"
            
    except ImportError:
        # Fallback without inquirer
        print(f"\nSuggested credit card name: {suggested_name}")
        if existing_cards:
            print("\nExisting credit cards:")
            for idx, card in enumerate(existing_cards, 1):
                print(f"  {idx}. {card}")
        
        choice = input("\nUse suggested name? (y/n/number for existing/type new name): ").strip()
        
        if choice.lower() == 'y':
            return suggested_name
        elif choice.lower() == 'n' or not choice:
            new_name = input("Enter credit card name: ").strip()
            return new_name if new_name else suggested_name or "Unknown Card"
        elif choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(existing_cards):
                return existing_cards[idx]
        
        return choice if choice else suggested_name or "Unknown Card"

def process_credit_card_statement(agent: Agent, file_path: str, card_name: str, existing_cards: List[str]) -> tuple:
    """Process a single credit card statement (PDF or CSV) and extract expense details.
    Returns: (card_data, agent_result)
    """
    # Extract text based on file type
    file_ext = Path(file_path).suffix.lower()
    
    if file_ext == '.csv':
        statement_text = extract_text_from_csv(file_path)
    else:  # PDF
        statement_text = extract_text_from_pdf(file_path)
    
    # Create prompt for the agent
    example_json = '''
{
  "credit_card": "Chase Sapphire",
  "expenses": [
    {
      "category": "Groceries",
      "amount": "125.50",
      "timestamp": "2024-01-15",
      "merchant": "Whole Foods"
    },
    {
      "category": "Dining",
      "amount": "45.00",
      "timestamp": "2024-01-16",
      "merchant": "Local Restaurant"
    }
  ]
}
'''
    
    prompt = f"""
Analyze this credit card statement and extract ALL expenses/transactions.

Return your response as a JSON object with the credit card name, confidence level, and expenses grouped together.
Only include expense transactions (debits), not credits or payments.

For the credit card name:
- Extract the credit card name from the statement if clearly visible
- Set "confidence" to "high" if the name is clearly stated, "low" if uncertain
- Use "{card_name}" as fallback if not found

For each expense, provide:
- category (e.g., Groceries, Dining, Transportation, Shopping, etc.)
- amount (numeric value)
- timestamp (date in YYYY-MM-DD format if available)
- merchant (the business/store name)

Example format:
{{
  "credit_card": "Chase Sapphire",
  "confidence": "high",
  "expenses": [
    {{
      "category": "Groceries",
      "amount": "125.50",
      "timestamp": "2024-01-15",
      "merchant": "Whole Foods"
    }}
  ]
}}

Credit Card Statement Text:
{statement_text}
"""

    # Call the agent
    agent_result = agent(prompt)
    
    # Extract text from AgentResult
    response_text = str(agent_result)
    
    # Parse the JSON response
    card_data = None
    try:
        # Extract JSON from response (handle potential markdown code blocks and extra text)
        json_str = response_text.strip()
        
        # Look for JSON in markdown code blocks
        if '```json' in json_str:
            start = json_str.find('```json') + 7
            end = json_str.find('```', start)
            json_str = json_str[start:end].strip()
        elif '```' in json_str:
            start = json_str.find('```') + 3
            end = json_str.find('```', start)
            json_str = json_str[start:end].strip()
        else:
            # Try to find JSON object by looking for { and }
            start = json_str.find('{')
            end = json_str.rfind('}')
            if start != -1 and end != -1:
                json_str = json_str[start:end+1]
        
        card_data = json.loads(json_str)
        
        # Check confidence and prompt if low
        confidence = card_data.get('confidence', 'high').lower()
        detected_name = card_data.get('credit_card', card_name)
        
        if confidence == 'low' or not detected_name or detected_name == card_name:
            # Prompt user to select or confirm credit card name
            confirmed_name = prompt_for_credit_card_name(detected_name, existing_cards)
            card_data['credit_card'] = confirmed_name
        else:
            card_data['credit_card'] = detected_name
        
        # Remove confidence field from final output
        card_data.pop('confidence', None)
        
        # Ensure expenses field exists
        if 'expenses' not in card_data:
            card_data['expenses'] = []
            
    except json.JSONDecodeError:
        card_data = {'credit_card': card_name, 'expenses': []}
    
    return card_data, agent_result

def progress_callback_handler(**kwargs):
    """Custom callback handler to show processing progress."""
    # Show dots for streaming text
    if "data" in kwargs and kwargs["data"]:
        print(".", end="", flush=True)
    
    # Show when cycle completes
    elif kwargs.get("complete", False):
        print(" ✓", flush=True)

def select_files_to_process(all_files: List[Path]) -> List[Path]:
    """Interactive file selection using inquirer library."""
    if not all_files:
        return []
    
    try:
        import inquirer
        
        # Create choices with file names
        choices = [file.name for file in all_files]
        
        questions = [
            inquirer.Checkbox(
                'files',
                message="Select statement files to process (use SPACE to select, ENTER to confirm)",
                choices=choices,
            ),
        ]
        
        answers = inquirer.prompt(questions)
        
        if not answers or not answers['files']:
            return []
        
        # Map selected names back to Path objects
        selected_names = set(answers['files'])
        selected_files = [f for f in all_files if f.name in selected_names]
        
        print(f"\n✓ Selected {len(selected_files)} file(s)")
        return selected_files
        
    except ImportError:
        print("Note: Install 'inquirer' for better file selection experience")
        print("      pip install inquirer")
        return _simple_file_selector(all_files)
    except Exception as e:
        print(f"Error with file selector: {e}")
        return _simple_file_selector(all_files)

def _simple_file_selector(all_files: List[Path]) -> List[Path]:
    """Simple file selection fallback."""
    print("\nAvailable statement files:")
    print("="*60)
    for idx, file in enumerate(all_files, 1):
        print(f"  {idx}. {file.name}")
    print("="*60)
    
    print("\nSelect files to process:")
    print("  - Enter numbers separated by commas (e.g., 1,3,5)")
    print("  - Enter 'all' to process all files")
    print("  - Press ENTER to quit")
    
    while True:
        choice = input("\nYour selection: ").strip().lower()
        
        if not choice:
            return []
        
        if choice == 'all':
            return all_files
        
        try:
            indices = [int(x.strip()) for x in choice.split(',')]
            selected_files = []
            
            for idx in indices:
                if 1 <= idx <= len(all_files):
                    selected_files.append(all_files[idx - 1])
                else:
                    print(f"  ⚠ Invalid number: {idx} (must be between 1 and {len(all_files)})")
                    selected_files = []
                    break
            
            if selected_files:
                print(f"\n✓ Selected {len(selected_files)} file(s)")
                return selected_files
        except ValueError:
            print("  ⚠ Invalid input. Please enter numbers separated by commas or 'all'")

def deduplicate_transactions(output_file: str = "all_transactions.csv"):
    """Remove duplicate transactions from the CSV file."""
    if not os.path.exists(output_file):
        return 0
    
    try:
        # Read all transactions
        with open(output_file, 'r', newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            transactions = list(reader)
        
        if not transactions:
            return 0
        
        # Deduplicate
        seen_keys = set()
        deduplicated = []
        duplicates_removed = 0
        
        for txn in transactions:
            key = (
                txn.get('credit_card', ''),
                txn.get('amount', ''),
                txn.get('timestamp', ''),
                txn.get('merchant', '')
            )
            if key not in seen_keys:
                deduplicated.append(txn)
                seen_keys.add(key)
            else:
                duplicates_removed += 1
        
        # Write back if duplicates were found
        if duplicates_removed > 0:
            with open(output_file, 'w', newline='', encoding='utf-8') as f:
                fieldnames = ['credit_card', 'category', 'amount', 'timestamp', 'merchant']
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(deduplicated)
        
        return duplicates_removed
    except Exception:
        return 0

def reconcile_categories(agent: Agent, output_file: str = "all_transactions.csv"):
    """Reconcile and standardize category names across all transactions."""
    if not os.path.exists(output_file):
        return
    
    try:
        # Read all transactions
        with open(output_file, 'r', newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            transactions = list(reader)
        
        if not transactions:
            return
        
        # Get unique categories
        categories = set(txn.get('category', '') for txn in transactions if txn.get('category'))
        
        if len(categories) <= 1:
            print("  ✓ No category reconciliation needed")
            return
        
        print(f"  Found {len(categories)} unique categories")
        print(f"  → Analyzing with LLM", end="", flush=True)
        
        # Ask LLM to create category mapping
        prompt = f"""
Analyze these transaction categories and create a standardized mapping.
Group similar/duplicate categories under a single standard name.

Current categories:
{', '.join(sorted(categories))}

Return a JSON object mapping each category to its standardized name.
Use clear, consistent category names like: Groceries, Dining, Transportation, Shopping, Entertainment, Health & Wellness, Utilities, Travel, etc.

Example format:
{{
  "Food & Dining": "Dining",
  "Restaurants": "Dining",
  "Grocery Store": "Groceries",
  "Grocery": "Groceries",
  "Gas": "Transportation",
  "Uber": "Transportation"
}}

Return ONLY the JSON mapping, no explanation.
"""
        
        agent_result = agent(prompt)
        response_text = str(agent_result)
        
        # Parse mapping
        json_str = response_text.strip()
        if '```json' in json_str:
            start = json_str.find('```json') + 7
            end = json_str.find('```', start)
            json_str = json_str[start:end].strip()
        elif '```' in json_str:
            start = json_str.find('```') + 3
            end = json_str.find('```', start)
            json_str = json_str[start:end].strip()
        else:
            start = json_str.find('{')
            end = json_str.rfind('}')
            if start != -1 and end != -1:
                json_str = json_str[start:end+1]
        
        category_mapping = json.loads(json_str)
        
        # Apply mapping to transactions
        changes_made = 0
        for txn in transactions:
            old_category = txn.get('category', '')
            if old_category in category_mapping:
                new_category = category_mapping[old_category]
                if new_category != old_category:
                    txn['category'] = new_category
                    changes_made += 1
        
        # Deduplicate before writing back
        seen_keys = set()
        deduplicated = []
        duplicates_removed = 0
        
        for txn in transactions:
            key = (
                txn.get('credit_card', ''),
                txn.get('amount', ''),
                txn.get('timestamp', ''),
                txn.get('merchant', '')
            )
            if key not in seen_keys:
                deduplicated.append(txn)
                seen_keys.add(key)
            else:
                duplicates_removed += 1
        
        # Write back to CSV
        with open(output_file, 'w', newline='', encoding='utf-8') as f:
            fieldnames = ['credit_card', 'category', 'amount', 'timestamp', 'merchant']
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(deduplicated)
        
        if duplicates_removed > 0:
            print(f"  ✓ Removed {duplicates_removed} duplicate(s)")
        
        print(" ✓")
        
        # Show summary
        new_categories = set(txn.get('category', '') for txn in transactions if txn.get('category'))
        print(f"  ✓ Standardized to {len(new_categories)} categories")
        print(f"  ✓ Updated {changes_made} transaction(s)")
        
        if changes_made > 0:
            print(f"\n  Category mapping applied:")
            for old_cat, new_cat in sorted(category_mapping.items()):
                if old_cat != new_cat:
                    print(f"    • {old_cat} → {new_cat}")
        
    except Exception as e:
        print(f"\n  ⚠ Category reconciliation failed: {str(e)}")

def save_to_csv(credit_cards_data: List[dict], output_file: str = "all_transactions.csv"):
    """Save transactions to CSV file, maintaining descending timestamp order and avoiding duplicates."""
    
    # Flatten all transactions into a single list
    all_transactions = []
    for card_data in credit_cards_data:
        card_name = card_data.get('credit_card', '')
        for expense in card_data.get('expenses', []):
            all_transactions.append({
                'credit_card': card_name,
                'category': expense.get('category', ''),
                'amount': expense.get('amount', ''),
                'timestamp': expense.get('timestamp', ''),
                'merchant': expense.get('merchant', '')
            })
    
    # Read existing transactions if file exists
    existing_transactions = []
    if os.path.exists(output_file):
        with open(output_file, 'r', newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            existing_transactions = list(reader)
    
    # Create a set of unique transaction identifiers to avoid duplicates
    # Using tuple of (credit_card, amount, timestamp, merchant) as unique key
    existing_keys = set()
    for txn in existing_transactions:
        key = (
            txn.get('credit_card', ''),
            txn.get('amount', ''),
            txn.get('timestamp', ''),
            txn.get('merchant', '')
        )
        existing_keys.add(key)
    
    # Add new transactions that don't already exist
    new_count = 0
    for txn in all_transactions:
        key = (
            txn['credit_card'],
            txn['amount'],
            txn['timestamp'],
            txn['merchant']
        )
        if key not in existing_keys:
            existing_transactions.append(txn)
            existing_keys.add(key)
            new_count += 1
    
    # Sort by timestamp in descending order (newest first)
    def parse_date(txn):
        try:
            return datetime.strptime(txn.get('timestamp', ''), '%Y-%m-%d')
        except:
            return datetime.min
    
    existing_transactions.sort(key=parse_date, reverse=True)
    
    # Write all transactions to CSV
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        fieldnames = ['credit_card', 'category', 'amount', 'timestamp', 'merchant']
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(existing_transactions)

def main():
    """Main function to process credit card statements."""
    import time
    start_time = time.time()
    
    # Initialize the Bedrock model (Claude Sonnet 4.5) with default AWS credentials
    model = BedrockModel(
        model_id="us.anthropic.claude-sonnet-4-20250514-v1:0"
    )
    
    # Create the agent with progress handler
    agent = Agent(
        system_prompt="You are an expert at analyzing credit card statements and extracting transaction details accurately.",
        model=model,
        callback_handler=progress_callback_handler
    )
    
    # Get statement files from the statements directory (PDF and CSV)
    statements_dir = Path("statements")
    if not statements_dir.exists():
        print("Error: 'statements' directory not found.")
        return
    
    all_files = sorted(list(statements_dir.glob("*.pdf")) + list(statements_dir.glob("*.csv")))
    if not all_files:
        print("No statement files found in 'statements' directory.")
        return
    
    # Let user select files to process
    statement_files = select_files_to_process(all_files)
    if not statement_files:
        print("No files selected. Exiting.")
        return
    
    credit_cards_data = []
    all_results = []
    
    print(f"\nProcessing {len(statement_files)} file(s)...\n")
    
    # Process each statement file
    for idx, statement_file in enumerate(statement_files, 1):
        # Extract card name from filename (you can customize this)
        card_name = statement_file.stem.replace('_', ' ').title()
        
        print(f"[{idx}/{len(statement_files)}] {statement_file.name}")
        print(f"  → Processing", end="", flush=True)
        
        try:
            # Get existing credit cards for selection
            existing_cards = get_existing_credit_cards()
            
            card_data, agent_result = process_credit_card_statement(
                agent, str(statement_file), card_name, existing_cards
            )
            credit_cards_data.append(card_data)
            all_results.append(agent_result)
            
            # Show transaction count
            txn_count = len(card_data.get('expenses', []))
            print(f"\n  ✓ Extracted {txn_count} transaction(s)\n")
        except Exception as e:
            print(f"  ✗ Error: {str(e)}\n")
    
    # Save to CSV file
    if credit_cards_data:
        save_to_csv(credit_cards_data)
        
        # Deduplicate first
        print("\n" + "="*60)
        print("Checking for duplicates...")
        print("="*60)
        dups_removed = deduplicate_transactions()
        if dups_removed > 0:
            print(f"  ✓ Removed {dups_removed} duplicate transaction(s)")
        else:
            print("  ✓ No duplicates found")
        
        # Reconcile categories after saving
        print("\n" + "="*60)
        print("Reconciling categories...")
        print("="*60)
        reconcile_categories(agent)
    
    # Calculate total token usage and cost
    total_input_tokens = 0
    total_output_tokens = 0
    total_tokens = 0
    
    for result in all_results:
        if hasattr(result, 'metrics') and result.metrics:
            usage = result.metrics.accumulated_usage
            total_input_tokens += usage.get('inputTokens', 0)
            total_output_tokens += usage.get('outputTokens', 0)
            total_tokens += usage.get('totalTokens', 0)
    
    # Claude Sonnet 4.5 pricing (as of Nov 2024)
    # Input: $3.00 per million tokens
    # Output: $15.00 per million tokens
    input_cost = (total_input_tokens / 1_000_000) * 3.00
    output_cost = (total_output_tokens / 1_000_000) * 15.00
    total_cost = input_cost + output_cost
    
    # Print summary
    end_time = time.time()
    total_transactions = sum(len(card.get('expenses', [])) for card in credit_cards_data)
    print(f"\n{'='*60}")
    print(f"Processing Summary")
    print(f"{'='*60}")
    print(f"Files processed: {len(statement_files)}")
    print(f"Total transactions: {total_transactions}")
    print(f"Time elapsed: {end_time - start_time:.2f}s")
    print(f"\nToken Usage:")
    print(f"  Input tokens:  {total_input_tokens:,}")
    print(f"  Output tokens: {total_output_tokens:,}")
    print(f"  Total tokens:  {total_tokens:,}")
    print(f"\nEstimated Cost:")
    print(f"  Input cost:  ${input_cost:.4f}")
    print(f"  Output cost: ${output_cost:.4f}")
    print(f"  Total cost:  ${total_cost:.4f}")
    print(f"\nOutput: all_transactions.csv")
    print(f"{'='*60}")

if __name__ == "__main__":
    main()
