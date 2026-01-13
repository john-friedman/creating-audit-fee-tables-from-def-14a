import polars as pl
from datamule import Portfolio
import re
from time import time

portfolio = Portfolio('auditfees2025')

portfolio.download_submissions(submission_type='DEF 14A', document_type='DEF 14A',
                               filing_date=('2025-01-01','2025-12-31'),provider='datamule-tar')

data_lst = []
text_lst = []
accession_list = []
footnotes_lst = []  
count = 0
s = time()
for sub in portfolio:

    count+=1
    if count % 10 == 0:
        print(f"Count: {count}. Time: {time()-s}")
    for doc in sub:
        if doc.extension in ['.htm','.html']:
            
            tables = doc.get_tables(contains_regex=[r'(?i)audit fee',r'(?i)tax fees'],description_regex=r'(?i)fee')
            if len(tables) > 0:
                table = tables[0]
                accession_list.append(doc.accession)
                data_lst.append(table.data)
                preamble_texts = '\n'.join([item.get('text') or item.get('textsmall', '') for item in (table.preamble or [])])
                postamble_texts = '\n'.join([item.get('text') or item.get('textsmall', '') for item in (table.postamble or [])])


                footnotes = [
                    [footnote.get('footnote_id', ''), footnote.get('text') or footnote.get('textsmall') or '']
                    for footnote in (table.footnotes or [])
                ]
                footnotes_lst.append(footnotes)
                

                text_lst.append([preamble_texts, postamble_texts])


# Build footnote lookup dictionary
footnote_lookup = {}
for accession, footnotes in zip(accession_list, footnotes_lst):
    footnote_ids = [fn[0] for fn in footnotes if fn[0]]  # Extract footnote IDs
    footnote_lookup[accession] = footnote_ids


def remove_footnote_refs(text, footnote_ids):
    """Remove footnote references from text"""
    if not text:
        return text
    
    cleaned = str(text)
    for footnote_id in footnote_ids:
        cleaned = cleaned.replace(footnote_id, '')
    
    return cleaned.strip()


def is_valid_audit_fee_table(table_data):
    """Validate if table matches audit fee format"""
    if len(table_data) < 2:  # Need at least header + 1 data row
        return False
    
    header = table_data[0]
    if len(header) < 2:  # Need at least fee type column + 1 year column
        return False
    
    # Check if ANY cell in first column contains fee-related keywords
    first_column = [row[0] for row in table_data]
    has_fee_keyword = any(
        any(keyword in str(cell).lower() for keyword in ['fee', 'tax', 'audit'])
        for cell in first_column
    )
    
    if not has_fee_keyword:
        return False
    
    # Check if other column headers contain years
    year_pattern = re.compile(r'(19|20)\d{2}')
    has_year_columns = any(year_pattern.search(str(col)) for col in header[1:])
    
    return has_year_columns


def parse_audit_fee_table(accession, table_data, footnote_lookup):
    """Parse table into normalized long format: [accession, fee_type, year, amount, footnote_ids]"""
    header = table_data[0]
    year_pattern = re.compile(r'(19|20)\d{2}')
    
    # Extract years from column headers
    year_columns = []
    for i, col_header in enumerate(header[1:], start=1):  # Skip first column
        match = year_pattern.search(str(col_header))
        if match:
            year_columns.append((i, match.group()))  # (column_index, year)
    
    # Get footnote IDs for this accession
    footnote_ids = footnote_lookup.get(accession, [])
    
    # Parse data rows
    parsed_rows = []
    for row in table_data[1:]:  # Skip header row
        if len(row) == 0:  # Skip empty rows
            continue
        
        fee_type = row[0]
        
        # Create a record for each year column
        for col_idx, year in year_columns:
            if col_idx < len(row):  # Make sure column exists in this row
                amount = row[col_idx]
                
                # Find matching footnote IDs in fee_type, year, or amount
                found_footnotes = []
                for footnote_id in footnote_ids:
                    # Check all three columns
                    if (footnote_id in str(fee_type) or 
                        footnote_id in str(year) or 
                        footnote_id in str(amount)):
                        found_footnotes.append(footnote_id)
                
                # Concatenate found footnotes
                footnote_ids_str = ', '.join(found_footnotes) if found_footnotes else ''
                
                # Clean the values by removing footnote references
                clean_fee_type = remove_footnote_refs(fee_type, footnote_ids)
                clean_year = remove_footnote_refs(year, footnote_ids)
                clean_amount = remove_footnote_refs(amount, footnote_ids)
                
                # Convert types explicitly
                try:
                    accession_int = int(accession)
                    year_int = int(clean_year)
                    parsed_rows.append([accession_int, clean_fee_type, year_int, clean_amount, footnote_ids_str])
                except (ValueError, TypeError) as e:
                    print(f"Skipping row due to conversion error: {e}")
                    print(f"  accession={accession}, year={clean_year}")
                    continue
    
    return parsed_rows


# Validate and parse tables
parsed_data = []
for accession, table_data in zip(accession_list, data_lst):
    if is_valid_audit_fee_table(table_data):
        parsed_rows = parse_audit_fee_table(accession, table_data, footnote_lookup)
        parsed_data.extend(parsed_rows)
    else:
        print(f"Skipping invalid table for accession: {accession}")


# Write parsed data to Parquet
if parsed_data:
    df_data = pl.DataFrame(
        parsed_data,
        schema={
            'accession': pl.Int64,
            'fee_type': pl.Utf8,
            'year': pl.Int64,
            'amount': pl.Utf8,
            'footnote_ids': pl.Utf8
        },
        orient='row'
    )
    df_data.write_parquet('audit_fees_data.parquet')

# Write preamble text to Parquet
preamble_data = []
for accession, texts in zip(accession_list, text_lst):
    if texts[0]:
        preamble_data.append([int(accession), texts[0]])


if preamble_data:
    df_preamble = pl.DataFrame(
        preamble_data,
        schema={
            'accession': pl.Int64,
            'preamble': pl.Utf8
        },
        orient='row'
    )
    df_preamble.write_parquet('audit_fees_preamble.parquet')

# Write postamble text to Parquet
postamble_data = []
for accession, texts in zip(accession_list, text_lst):
    if texts[1]:  # Only write if postamble is not empty
        try:
            postamble_data.append([int(accession), texts[1]])
        except (ValueError, TypeError):
            print(f"Skipping postamble for invalid accession: {accession}")

if postamble_data:
    df_postamble = pl.DataFrame(
        postamble_data,
        schema={
            'accession': pl.Int64,
            'postamble': pl.Utf8
        },
        orient='row'
    )
    df_postamble.write_parquet('audit_fees_postamble.parquet')

# Write footnotes to Parquet
footnote_data = []
for accession, footnotes in zip(accession_list, footnotes_lst):
    for footnote_id_text in footnotes:
        try:
            footnote_data.append([int(accession)] + footnote_id_text)
        except (ValueError, TypeError):
            print(f"Skipping footnote for invalid accession: {accession}")

if footnote_data:
    df_footnotes = pl.DataFrame(
        footnote_data,
        schema={
            'accession': pl.Int64,
            'footnote_id': pl.Utf8,
            'footnote_text': pl.Utf8
        },
        orient='row'
    )
    df_footnotes.write_parquet('audit_fees_footnotes.parquet')