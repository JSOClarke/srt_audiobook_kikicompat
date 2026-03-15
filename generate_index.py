import os
import json
import re
import urllib.request
import urllib.parse
import time

directory_path = r"c:\Users\drjopari\Downloads\drive-download-20260315T133307Z-3-001"
metadata_file = os.path.join(directory_path, "metadata.json")
covers_dir = os.path.join(directory_path, "covers")

if not os.path.exists(covers_dir):
    os.makedirs(covers_dir)

# Load existing metadata cache
metadata_cache = {}
if os.path.exists(metadata_file):
    with open(metadata_file, 'r', encoding='utf-8') as f:
        metadata_cache = json.load(f)

def clean_title(filename):
    """Extracts a cleaner title and potential ID from the filename."""
    # Remove .srt
    name = filename[:-4]
    
    # Try to extract ID like [B01HT56OU8]
    id_match = re.search(r'\[(.*?)\]', name)
    book_id = id_match.group(1) if id_match else None
    
    # Remove the ID part for a cleaner title to search
    clean_name = re.sub(r'\s*\[.*?\]\s*', '', name).strip()
    
    # Remove some common volume numbers like " 1", " 2", "(上)", etc.
    clean_name = re.sub(r'\s*(\d+|[上下中]|\(\w+\))$', '', clean_name).strip()
    
    return name, clean_name, book_id

def download_image(url, filepath):
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req) as response, open(filepath, 'wb') as out_file:
            out_file.write(response.read())
        return True
    except Exception as e:
        print(f"Error downloading image from {url}: {e}")
        return False

def get_srt_duration(filepath):
    """Reads the last few lines of an SRT file to find the final timestamp."""
    try:
        with open(filepath, 'rb') as f:
            # Go to the end of the file
            f.seek(0, os.SEEK_END)
            filesize = f.tell()
            
            # Read the last chunk (e.g. 500 bytes) to find the final timestamp
            chunk_size = min(filesize, 500)
            f.seek(-chunk_size, os.SEEK_END)
            last_lines = f.read().decode('utf-8', errors='ignore')
            
            # Find all timestamps like "00:00:00,000 --> 00:00:00,000"
            timestamps = re.findall(r'(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})', last_lines)
            
            if timestamps:
                # The very last timestamp found
                last_end_time = timestamps[-1][1]
                # Convert 'HH:MM:SS,mmm' into something more readable like 'HH:MM:SS'
                return last_end_time.split(',')[0]
                
    except Exception as e:
        print(f"Error reading SRT duration for {filepath}: {e}")
        
    return "Unknown"

def fetch_book_metadata(clean_name):
    """Fetches book metadata from Google Books API."""
    if clean_name in metadata_cache:
        # If we have an older cache entry that misses the 'categories' field, we want to re-fetch
        if 'categories' in metadata_cache[clean_name]:
            return metadata_cache[clean_name]
        
    print(f"Fetching metadata for: {clean_name}")
    
    query = urllib.parse.quote(clean_name)
    url = f"https://www.googleapis.com/books/v1/volumes?q=intitle:{query}&langRestrict=ja&maxResults=1"
    
    try:
        # Prevent hitting rate limits
        time.sleep(0.5)
        
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req) as response:
            data = json.loads(response.read().decode('utf-8'))
            
            if 'items' in data and len(data['items']) > 0:
                volume_info = data['items'][0].get('volumeInfo', {})
                image_links = volume_info.get('imageLinks', {})
                
                # Try to get larger images by modifying the URL if it exists
                thumbnail_url = image_links.get('thumbnail', '')
                if thumbnail_url:
                    thumbnail_url = thumbnail_url.replace('zoom=1', 'zoom=2').replace('http:', 'https:')
                
                metadata = {
                    "title": volume_info.get('title', clean_name),
                    "authors": volume_info.get('authors', []),
                    "description": volume_info.get('description', ''),
                    "coverUrl": thumbnail_url,
                    "categories": volume_info.get('categories', [])
                }
            else:
                metadata = {
                    "title": clean_name,
                    "authors": [],
                    "description": '',
                    "coverUrl": '',
                    "categories": []
                }
                
            metadata_cache[clean_name] = metadata
            
            # Save cache incrementally
            with open(metadata_file, 'w', encoding='utf-8') as f:
                json.dump(metadata_cache, f, ensure_ascii=False, indent=2)
                
            return metadata
            
    except Exception as e:
        print(f"Error fetching metadata for {clean_name}: {e}")
        return {
            "title": clean_name,
            "authors": [],
            "description": '',
            "coverUrl": '',
            "categories": []
        }

srt_files = []

try:
    for root, _, files in os.walk(directory_path):
        # Skip covers directory
        if root.endswith("covers"):
            continue
            
        for filename in files:
            if filename.endswith(".srt"):
                relative_path = os.path.relpath(os.path.join(root, filename), directory_path)
                original_name, clean_name, book_id = clean_title(filename)
                
                metadata = fetch_book_metadata(clean_name)
                
                absolute_path = os.path.join(root, filename)
                duration = get_srt_duration(absolute_path)
                
                # Handle cover image downloading
                local_cover_path = ''
                if metadata.get('coverUrl'):
                    # Create a safe filename for the cover
                    safe_cover_name = re.sub(r'[^a-zA-Z0-9_\u3000-\u303f\u3040-\u309f\u30a0-\u30ff\uff00-\uff9f\u4e00-\u9faf\u3400-\u4dbf]', '_', clean_name) + ".jpg"
                    cover_filepath = os.path.join(covers_dir, safe_cover_name)
                    
                    relative_cover_path = f"covers/{safe_cover_name}"
                    
                    # Download if it doesn't exist
                    if not os.path.exists(cover_filepath):
                        print(f"Downloading cover for {clean_name}...")
                        if download_image(metadata['coverUrl'], cover_filepath):
                            local_cover_path = relative_cover_path
                    else:
                        local_cover_path = relative_cover_path

                srt_files.append({
                    "path": relative_path.replace("\\", "/"),
                    "originalName": original_name,
                    "bookId": book_id,
                    "title": metadata['title'],
                    "authors": metadata['authors'],
                    "cover": local_cover_path,
                    "categories": metadata.get('categories', []),
                    "duration": duration
                })
except KeyboardInterrupt:
    print("\nDownload interrupted! Generating index.html with the files processed so far...")
    # Add any remaining files that weren't processed yet without fetching metadata
    for root, _, files in os.walk(directory_path):
        if root.endswith("covers"): continue
        for filename in files:
            if filename.endswith(".srt"):
                relative_path = os.path.relpath(os.path.join(root, filename), directory_path)
                if not any(f["path"] == relative_path.replace("\\", "/") for f in srt_files):
                    original_name, clean_name, book_id = clean_title(filename)
                    absolute_path = os.path.join(root, filename)
                    duration = get_srt_duration(absolute_path)
                    
                    # Try to fetch from cache, otherwise fallback
                    metadata = fetch_book_metadata(clean_name) if clean_name in metadata_cache else None
                    
                    srt_files.append({
                        "path": relative_path.replace("\\", "/"),
                        "originalName": original_name,
                        "bookId": book_id,
                        "title": metadata['title'] if metadata else clean_name,
                        "authors": metadata['authors'] if metadata else [],
                        "cover": "", # We skip cover mapping in fallback since it may not be downloaded
                        "categories": metadata.get('categories', []) if metadata else [],
                        "duration": duration
                    })

# Sort alphabetically by title
srt_files.sort(key=lambda x: x["title"])

html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>文庫</title>
    <style>
        :root {{
            --bg-color: #121212;
            --text-color: #ffffff;
            --primary-color: #e63946; /* Accent color: sharp red */
            --border-color: #333333;
            --card-bg: #1e1e1e;
            --hover-bg: #2a2a2a;
            --secondary-text: #a0a0a0;
        }}
        
        body {{
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            background-color: var(--bg-color);
            color: var(--text-color);
            margin: 0;
            padding: 2rem;
            display: flex;
            flex-direction: column;
            align-items: center;
        }}
        
        h1 {{
            font-size: 2.8rem;
            margin-bottom: 2.5rem;
            font-weight: 800;
            color: var(--text-color);
            text-transform: uppercase;
            letter-spacing: 2px;
            border-bottom: 4px solid var(--primary-color);
            padding-bottom: 0.5rem;
        }}

        .search-container {{
            width: 100%;
            max-width: 800px;
            margin-bottom: 3rem;
            position: relative;
            display: flex;
            gap: 1rem;
            flex-wrap: wrap;
            justify-content: center;
        }}

        #searchInput {{
            width: 100%;
            padding: 1.2rem 2rem;
            font-size: 1.1rem;
            border-radius: 0;
            border: 2px solid var(--border-color);
            background-color: var(--card-bg);
            color: var(--text-color);
            outline: none;
            transition: all 0.2s ease;
            box-sizing: border-box;
        }}

        #searchInput:focus {{
            border-color: var(--primary-color);
        }}

        .genre-dropdown, .sort-dropdown {{
            padding: 0 1.5rem;
            font-size: 1rem;
            border-radius: 0;
            border: 2px solid var(--border-color);
            background-color: var(--card-bg);
            color: var(--text-color);
            outline: none;
            cursor: pointer;
            transition: all 0.2s ease;
            max-width: 250px;
            height: 3.5rem;
        }}

        .genre-dropdown:focus, .sort-dropdown:focus {{
            border-color: var(--primary-color);
        }}

        .results-container {{
            width: 100%;
            max-width: 1200px;
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
            gap: 2rem;
        }}

        .srt-card {{
            background-color: var(--card-bg);
            border-radius: 0;
            overflow: hidden;
            text-decoration: none;
            color: var(--text-color);
            transition: all 0.2s ease;
            border: 1px solid var(--border-color);
            display: flex;
            flex-direction: column;
            height: 100%;
        }}

        .srt-card:hover {{
            transform: translateY(-4px);
            border-color: var(--primary-color);
            box-shadow: 4px 4px 0px 0px var(--primary-color);
        }}

        .card-cover-container {{
            width: 100%;
            height: 300px;
            background-color: #0a0a0a;
            position: relative;
            overflow: hidden;
            display: flex;
            align-items: center;
            justify-content: center;
            border-bottom: 1px solid var(--border-color);
        }}

        .card-cover {{
            width: 100%;
            height: 100%;
            object-fit: contain;
            transition: transform 0.5s ease;
        }}
        
        .srt-card:hover .card-cover {{
            transform: scale(1.05);
        }}

        .card-placeholder {{
            font-size: 4rem;
            color: var(--border-color);
            background-color: #121212;
            width: 100%;
            height: 100%;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: bold;
            font-family: monospace;
        }}

        .card-content {{
            padding: 1.5rem;
            display: flex;
            flex-direction: column;
            flex-grow: 1;
        }}

        .book-title {{
            font-weight: 700;
            font-size: 1.25rem;
            margin-bottom: 0.5rem;
            word-break: break-word;
            line-height: 1.3;
            color: #f8fafc;
        }}

        .book-authors {{
            font-size: 0.95rem;
            color: #cbd5e1;
            margin-bottom: 1rem;
            font-weight: 500;
        }}

        .metadata-tags {{
            display: flex;
            flex-wrap: wrap;
            gap: 0.5rem;
            margin-top: auto;
            border-top: 1px solid rgba(255,255,255,0.05);
            padding-top: 1rem;
        }}

        .tag {{
            font-size: 0.75rem;
            padding: 0.3rem 0.6rem;
            border-radius: 0;
            background-color: #2a2a2a;
            color: #e0e0e0;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 1px;
            border: 1px solid #444;
        }}

        .tag.original-name {{
            background-color: transparent;
            color: #666;
            max-width: 100%;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
            border: 1px dashed #444;
        }}

        .tag.book-id {{
            border-color: #555;
            color: #fff;
        }}
        
        .tag.category {{
            background-color: #1a1a1a;
            color: var(--primary-color);
            border-color: var(--primary-color);
        }}

        .tag.duration {{
            background-color: transparent;
            color: #a0a0a0;
            border-color: #a0a0a0;
            font-family: monospace;
        }}
        
        .no-results {{
            grid-column: 1 / -1;
            text-align: center;
            padding: 4rem;
            color: var(--secondary-text);
            font-size: 1.3rem;
            background-color: var(--card-bg);
            border-radius: 0;
            border: 2px dashed var(--border-color);
            font-weight: 500;
        }}
    </style>
</head>
<body>
    <h1>文庫</h1>
    
    <div class="search-container">
        <input type="text" id="searchInput" placeholder="Search by title, author, or file name..." autocomplete="off">
        <select id="genreSelect" class="genre-dropdown">
            <option value="">All Genres</option>
            <!-- Genres will be populated here -->
        </select>
        <select id="sortSelect" class="sort-dropdown">
            <option value="alpha-asc">A-Z (Title)</option>
            <option value="alpha-desc">Z-A (Title)</option>
            <option value="duration-asc">Duration (Shortest)</option>
            <option value="duration-desc">Duration (Longest)</option>
        </select>
    </div>

    <div class="results-container" id="resultsContainer">
        <!-- Results will be populated here -->
    </div>

    <script>
        const srtFiles = {json.dumps(srt_files, ensure_ascii=False)};
        
        const searchInput = document.getElementById('searchInput');
        const genreSelect = document.getElementById('genreSelect');
        const sortSelect = document.getElementById('sortSelect');
        const resultsContainer = document.getElementById('resultsContainer');

        function parseDuration(timeStr) {{
            if (!timeStr || timeStr === 'Unknown') return -1;
            const parts = timeStr.split(':').map(Number);
            if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2];
            if (parts.length === 2) return parts[0] * 60 + parts[1];
            return -1;
        }}

        // Extract all unique categories
        const allCategories = new Set();
        srtFiles.forEach(f => {{
            if (f.categories) {{
                f.categories.forEach(c => allCategories.add(c));
            }}
        }});
        
        // Populate genre dropdown
        Array.from(allCategories).sort().forEach(category => {{
            const option = document.createElement('option');
            option.value = category;
            option.textContent = category;
            genreSelect.appendChild(option);
        }});

        function renderResults(query = '', genre = '') {{
            const normalizedQuery = query.toLowerCase().trim();
            const filteredFiles = srtFiles.filter(file => {{
                // Search across multiple fields
                const searchString = [
                    file.title, 
                    file.originalName, 
                    ...(file.authors || []),
                    file.bookId || ''
                ].join(' ').toLowerCase();
                
                const matchesSearch = searchString.includes(normalizedQuery);
                const matchesGenre = genre === '' || (file.categories && file.categories.includes(genre));
                
                return matchesSearch && matchesGenre;
            }});

            const sortVal = sortSelect.value;
            filteredFiles.sort((a, b) => {{
                if (sortVal === 'alpha-asc') return a.title.localeCompare(b.title);
                if (sortVal === 'alpha-desc') return b.title.localeCompare(a.title);
                if (sortVal === 'duration-asc' || sortVal === 'duration-desc') {{
                    const dA = parseDuration(a.duration);
                    const dB = parseDuration(b.duration);
                    // Unknowns at the very end
                    if (dA === -1 && dB === -1) return 0;
                    if (dA === -1) return 1;
                    if (dB === -1) return -1;
                    return sortVal === 'duration-asc' ? (dA - dB) : (dB - dA);
                }}
                return 0;
            }});

            resultsContainer.innerHTML = '';

            if (filteredFiles.length === 0) {{
                resultsContainer.innerHTML = '<div class="no-results">No subtitles found matching "'+query+'"</div>';
                return;
            }}

            filteredFiles.forEach(file => {{
                const a = document.createElement('a');
                a.href = file.path;
                a.className = 'srt-card';
                a.target = "_blank";
                
                // Cover Image
                const coverContainer = document.createElement('div');
                coverContainer.className = 'card-cover-container';
                
                if (file.cover) {{
                    const img = document.createElement('img');
                    img.src = file.cover;
                    img.className = 'card-cover';
                    img.alt = file.title;
                    img.loading = "lazy";
                    // Fallback if image fails to load
                    img.onerror = function() {{
                        this.style.display = 'none';
                        coverContainer.innerHTML = `<div class="card-placeholder">${{file.title.charAt(0)}}</div>`;
                    }};
                    coverContainer.appendChild(img);
                }} else {{
                    coverContainer.innerHTML = `<div class="card-placeholder">${{file.title.charAt(0)}}</div>`;
                }}
                
                // Content Container
                const content = document.createElement('div');
                content.className = 'card-content';
                
                const title = document.createElement('div');
                title.className = 'book-title';
                title.textContent = file.title;
                
                const authors = document.createElement('div');
                authors.className = 'book-authors';
                authors.textContent = file.authors && file.authors.length > 0 ? file.authors.join(', ') : 'Unknown Author';
                
                const tags = document.createElement('div');
                tags.className = 'metadata-tags';
                
                // ID Tag
                if (file.bookId) {{
                    const idTag = document.createElement('span');
                    idTag.className = 'tag book-id';
                    idTag.textContent = file.bookId;
                    tags.appendChild(idTag);
                }}
                
                // Categories Tag
                if (file.categories && file.categories.length > 0) {{
                    file.categories.forEach(cat => {{
                        const catTag = document.createElement('span');
                        catTag.className = 'tag category';
                        catTag.textContent = cat;
                        tags.appendChild(catTag);
                    }});
                }}
                
                // Duration Tag
                if (file.duration && file.duration !== 'Unknown') {{
                    const durTag = document.createElement('span');
                    durTag.className = 'tag duration';
                    durTag.textContent = '⏱ ' + file.duration;
                    tags.appendChild(durTag);
                }}
                
                // Original Filename Tag
                const origTag = document.createElement('span');
                origTag.className = 'tag original-name';
                origTag.textContent = file.originalName;
                origTag.title = file.originalName;
                tags.appendChild(origTag);
                
                content.appendChild(title);
                content.appendChild(authors);
                content.appendChild(tags);
                
                a.appendChild(coverContainer);
                a.appendChild(content);
                resultsContainer.appendChild(a);
            }});
        }}

        // Initial render
        renderResults();

        // Listen for search input
        searchInput.addEventListener('input', (e) => {{
            renderResults(e.target.value, genreSelect.value);
        }});
        
        // Listen for genre selection
        genreSelect.addEventListener('change', (e) => {{
            renderResults(searchInput.value, e.target.value);
        }});
        
        // Listen for sort selection
        sortSelect.addEventListener('change', () => {{
            renderResults(searchInput.value, genreSelect.value);
        }});
    </script>
</body>
</html>
"""

index_path = os.path.join(directory_path, "index.html")
with open(index_path, "w", encoding="utf-8") as f:
    f.write(html_content)

print(f"Successfully generated index.html at {{index_path}} with {{len(srt_files)}} files.")
