#!/usr/bin/env python3
"""
Update database: Change w_type from 'pdf' to 'pdfs'
"""

import os
from dotenv import load_dotenv
import psycopg

# Load environment variables
load_dotenv()

DATABASE_URL = os.environ.get('DATABASE_URL')

if not DATABASE_URL:
    print("Error: DATABASE_URL environment variable not set")
    exit(1)

try:
    print("Connecting to database...")
    conn = psycopg.connect(DATABASE_URL)
    cursor = conn.cursor()
    
    # Update w_type from 'pdf' to 'pdfs'
    print("Updating w_type from 'pdf' to 'pdfs'...")
    cursor.execute("UPDATE mm.mm_work SET w_type = 'pdfs' WHERE w_type = 'pdf'")
    updated_count = cursor.rowcount
    
    conn.commit()
    
    # Verify the change
    cursor.execute("SELECT COUNT(*) FROM mm.mm_work WHERE w_type = 'pdfs'")
    pdfs_count = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM mm.mm_work WHERE w_type = 'pack'")
    packs_count = cursor.fetchone()[0]
    
    print("\nUpdate completed!")
    print(f"   - Updated records: {updated_count}")
    print(f"   - Total PDFs (w_type='pdfs'): {pdfs_count}")
    print(f"   - Total Packs (w_type='pack'): {packs_count}")
    print(f"   - Total records: {pdfs_count + packs_count}")
    
    cursor.close()
    conn.close()
    
except Exception as e:
    print(f"Error: {str(e)}")
    exit(1)
