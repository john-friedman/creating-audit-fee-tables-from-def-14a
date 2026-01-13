import polars as pl

# Read and display head of each parquet file
print("=== audit_fees_data.parquet ===")
df_data = pl.read_parquet('audit_fees_data.parquet')

print(df_data.n_unique(subset='accession'))
exit(0)
df_data.write_csv('auditfees.csv')
print(df_data.head())
print(f"Shape: {df_data.shape}")
print()

print("=== audit_fees_preamble.parquet ===")
try:
    df_preamble = pl.read_parquet('audit_fees_preamble.parquet')
    print(df_preamble.head())
    print(f"Shape: {df_preamble.shape}")
except:
    print("File not found or empty")
print()

print("=== audit_fees_postamble.parquet ===")
try:
    df_postamble = pl.read_parquet('audit_fees_postamble.parquet')
    print(df_postamble.head())
    print(f"Shape: {df_postamble.shape}")
except:
    print("File not found or empty")
print()

print("=== audit_fees_footnotes.parquet ===")
try:
    df_footnotes = pl.read_parquet('audit_fees_footnotes.parquet')
    print(df_footnotes.head())
    print(f"Shape: {df_footnotes.shape}")
except:
    print("File not found or empty")