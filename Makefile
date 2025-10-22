# Python formatting commands
.PHONY: format format-check lint

# Format all Python files
format:
	black .
	isort .

# Check formatting without making changes
format-check:
	black --check .
	isort --check-only .

# Run both formatting and linting
lint: format-check
	@echo "Formatting check passed"

# Install formatting tools
install-tools:
	pip install black isort

# Help
help:
	@echo "Available commands:"
	@echo "  format        - Format all Python files with black and isort"
	@echo "  format-check  - Check formatting without making changes"
	@echo "  lint          - Run formatting checks"
	@echo "  install-tools - Install black and isort"
