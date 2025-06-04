class StockSearch {
    constructor(inputElement, resultsContainer, onSelectCallback) {
        this.input = inputElement;
        this.resultsContainer = resultsContainer;
        this.onSelect = onSelectCallback;
        this.debounceTimeout = null;
        this.setupEventListeners();
    }

    setupEventListeners() {
        // Add input event listener with debounce
        this.input.addEventListener('input', () => {
            clearTimeout(this.debounceTimeout);
            this.debounceTimeout = setTimeout(() => this.handleSearch(), 300);
        });

        // Close results when clicking outside
        document.addEventListener('click', (e) => {
            if (!this.input.contains(e.target) && !this.resultsContainer.contains(e.target)) {
                this.clearResults();
            }
        });
    }

    async handleSearch() {
        const query = this.input.value.trim();
        if (query.length < 2) {
            this.clearResults();
            return;
        }

        try {
            const response = await fetch(`/api/search/?q=${encodeURIComponent(query)}`);
            const data = await response.json();

            if (response.ok) {
                this.displayResults(data.results);
            } else {
                console.error('Search error:', data.error);
            }
        } catch (error) {
            console.error('Search failed:', error);
        }
    }

    displayResults(results) {
        this.clearResults();
        
        if (results.length === 0) {
            const noResults = document.createElement('div');
            noResults.className = 'p-3 text-muted';
            noResults.textContent = 'No stocks found';
            this.resultsContainer.appendChild(noResults);
            this.resultsContainer.style.display = 'block';
            return;
        }

        results.forEach(stock => {
            const resultItem = document.createElement('div');
            resultItem.className = 'search-result-item p-2 cursor-pointer hover:bg-gray-100';
            resultItem.innerHTML = `
                <div class="d-flex justify-content-between align-items-center">
                    <div>
                        <strong>${stock.symbol}</strong>
                        <div class="text-muted small">${stock.name}</div>
                    </div>
                    <div class="text-end">
                        <div>₹${stock.price.toFixed(2)}</div>
                        <div class="text-muted small">${stock.sector || ''}</div>
                    </div>
                </div>
            `;

            resultItem.addEventListener('click', () => {
                this.onSelect(stock);
                this.clearResults();
                this.input.value = stock.symbol;
            });

            this.resultsContainer.appendChild(resultItem);
        });

        this.resultsContainer.style.display = 'block';
    }

    clearResults() {
        this.resultsContainer.innerHTML = '';
        this.resultsContainer.style.display = 'none';
    }
} 