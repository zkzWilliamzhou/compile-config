#!/usr/bin/env python3
"""
compile-config - Compile-time Configuration Generator v2.0
Converts YAML/JSON/TOML to type-safe C++ headers with zero runtime overhead
Zero dependencies: Built-in parsers for YAML/JSON/TOML
"""

__version__ = "2.0.0"
__author__ = "compile-config team"

import argparse
import json
import sys
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, get_type_hints
from datetime import datetime, date, time

# ============================================================================
# Built-in Simple YAML Parser (Zero Runtime Dependencies)
# ============================================================================

class SimpleYAML:
    """Minimal YAML parser for configuration files - zero runtime dependencies"""
    
    @staticmethod
    def parse(content: str) -> Dict[str, Any]:
        """Parse YAML content to Python dict"""
        result = {}
        lines = content.split('\n')
        current_path = []
        indent_stack = [-1]
        
        for line in lines:
            # Skip empty lines and comments
            stripped = line.lstrip()
            if not stripped or stripped.startswith('#'):
                continue
            
            indent = len(line) - len(stripped)
            
            # Handle indentation changes
            while indent <= indent_stack[-1]:
                indent_stack.pop()
                if current_path:
                    current_path.pop()
            
            # Parse key-value
            if ':' in stripped:
                key_part, _, value_part = stripped.partition(':')
                key = key_part.strip()
                value = value_part.strip()
                
                # Navigate to current dict position
                current = result
                for path_key in current_path:
                    current = current[path_key]
                
                if value == '':
                    # Nested dict
                    current[key] = {}
                    current_path.append(key)
                    indent_stack.append(indent)
                else:
                    # Parse value
                    current[key] = SimpleYAML._parse_value(value)
        
        return result
    
    @staticmethod
    def _parse_value(value: str) -> Any:
        """Parse a YAML value to Python type"""
        if value.startswith('"') and value.endswith('"'):
            return value[1:-1]
        if value.startswith("'") and value.endswith("'"):
            return value[1:-1]
        if value.lower() == 'true':
            return True
        if value.lower() == 'false':
            return False
        if value.lower() == 'null' or value == '~':
            return None
        
        # Try integer
        try:
            return int(value)
        except ValueError:
            pass
        
        # Try float
        try:
            return float(value)
        except ValueError:
            pass
        
        # Boolean-like
        if value in ('yes', 'on'):
            return True
        if value in ('no', 'off'):
            return False
        
        return value
    
    @staticmethod
    def parse_json(content: str) -> Dict[str, Any]:
        """Parse JSON content"""
        return json.loads(content)
    
    @staticmethod
    def parse_toml(content: str) -> Dict[str, Any]:
        """Parse TOML content - simplified parser"""
        result = {}
        current_section = result

        for line in content.split('\n'):
            line = line.strip()

            # Skip empty lines and comments
            if not line or line.startswith('#'):
                continue

            # Section header: every component is a nested table.
            if line.startswith('[') and line.endswith(']'):
                section_name = line[1:-1].strip()
                current_section = result
                for k in section_name.split('.'):
                    if k not in current_section:
                        current_section[k] = {}
                    current_section = current_section[k]
            elif '=' in line:
                key, _, value = line.partition('=')
                key = key.strip()
                value = value.strip()
                
                # Remove quotes
                if (value.startswith('"') and value.endswith('"')) or \
                   (value.startswith("'") and value.endswith("'")):
                    value = value[1:-1]
                elif value.lower() == 'true':
                    value = True
                elif value.lower() == 'false':
                    value = False
                elif value.lower() == 'null':
                    value = None
                else:
                    try:
                        value = int(value)
                    except ValueError:
                        try:
                            value = float(value)
                        except ValueError:
                            pass
                
                current_section[key] = value
        
        return result


# ============================================================================
# Config Parser
# ============================================================================

class ConfigParser:
    """Parse a configuration file into a dict, dispatching on its extension.

    Thin, dependency-free facade over SimpleYAML's three format parsers.
    """

    @staticmethod
    def parse(path) -> Dict[str, Any]:
        path = Path(path)
        suffix = path.suffix.lower()
        content = path.read_text(encoding='utf-8')
        if suffix in ('.yaml', '.yml'):
            return SimpleYAML.parse(content)
        if suffix == '.json':
            return SimpleYAML.parse_json(content)
        if suffix == '.toml':
            return SimpleYAML.parse_toml(content)
        raise ValueError(f"Unsupported configuration format: {suffix}")

    @staticmethod
    def parse_yaml(path) -> Dict[str, Any]:
        return SimpleYAML.parse(Path(path).read_text(encoding='utf-8'))

    @staticmethod
    def parse_json(path) -> Dict[str, Any]:
        return SimpleYAML.parse_json(Path(path).read_text(encoding='utf-8'))

    @staticmethod
    def parse_toml(path) -> Dict[str, Any]:
        return SimpleYAML.parse_toml(Path(path).read_text(encoding='utf-8'))


# ============================================================================
# C++ Header Generator
# ============================================================================

class CppHeaderGenerator:
    """Generate C++ header from configuration - compile-time evaluation"""
    
    VALID_CPP_IDENTIFIER = re.compile(r'^[a-zA-Z_][a-zA-Z0-9_]*$')
    
    def __init__(self, config: Dict[str, Any], struct_name: str = "Config"):
        self.config = config
        self.struct_name = struct_name
        self._validated = False
        
    def _get_cpp_type(self, value: Any, key: str = "") -> str:
        """Determine C++ type from Python value"""
        # Validate key when one is supplied. Recursive calls for list element
        # types pass no key, so there is nothing to validate there.
        if key and not self.VALID_CPP_IDENTIFIER.match(key):
            raise ValueError(f"Invalid C++ identifier key: '{key}'")
        
        if isinstance(value, bool):
            return 'bool'
        elif isinstance(value, int):
            if abs(value) > 2147483647:
                return 'int64_t'
            return 'int'
        elif isinstance(value, float):
            if value != value:  # NaN check
                raise ValueError(f"NaN not allowed for key: {key}")
            return 'double'
        elif isinstance(value, str):
            return 'std::string_view'
        elif isinstance(value, (datetime, date, time)):
            return 'std::string_view'  # ISO 8601 format
        elif isinstance(value, list):
            if not value:
                return 'std::array<std::string_view, 0>'
            # Validate uniform types
            types = set(self._get_cpp_type(v) for v in value)
            if len(types) > 1:
                raise ValueError(f"Mixed types in list for key '{key}': {types}")
            elem_type = types.pop()
            if elem_type.startswith('std::'):
                return f'std::array<{elem_type}, {len(value)}>'
            return f'std::array<{elem_type}, {len(value)}>'
        elif isinstance(value, dict):
            return 'struct'
        else:
            raise TypeError(f"Unsupported type {type(value)} for key: {key}")
    
    def _to_cpp_value(self, value: Any) -> str:
        """Convert Python value to C++ literal string"""
        if isinstance(value, bool):
            return 'true' if value else 'false'
        elif isinstance(value, (int, float)):
            if isinstance(value, float) and (value != value or abs(value) == float('inf')):
                raise ValueError(f"Invalid float value: {value}")
            return str(value)
        elif isinstance(value, str):
            # Escape special characters
            escaped = value.replace('\\', '\\\\').replace('"', '\\"')
            return f'"{escaped}"'
        elif isinstance(value, (datetime, date, time)):
            return f'"{value.isoformat()}"'
        elif isinstance(value, list):
            if not value:
                return '{}'
            items = ', '.join(self._to_cpp_value(v) for v in value)
            return f'{{{items}}}'
        elif isinstance(value, dict):
            return '{}'  # Placeholder for nested
        elif value is None:
            return 'std::nullopt'
        else:
            return 'nullptr'
    
    def _validate_config(self) -> None:
        """Validate configuration structure"""
        if not isinstance(self.config, dict):
            raise ValueError("Configuration must be a dictionary")
        if not self.struct_name:
            raise ValueError("Structure name cannot be empty")
        
        def validate_recursive(d: Dict, depth: int = 0):
            if depth > 100:
                raise ValueError("Configuration nesting too deep (max 100)")
            for k, v in d.items():
                if not self.VALID_CPP_IDENTIFIER.match(k):
                    raise ValueError(f"Invalid identifier: '{k}'")
                if isinstance(v, dict):
                    validate_recursive(v, depth + 1)
                elif isinstance(v, list):
                    for item in v:
                        if isinstance(item, dict):
                            validate_recursive(item, depth + 1)
        
        validate_recursive(self.config)
        self._validated = True
    
    def generate(self) -> str:
        """Generate C++ header file content"""
        self._validate_config()
        
        lines = [
            '// Auto-generated by compile-config v2.0 - DO NOT EDIT',
            '#pragma once',
            '#include <string_view>',
            '#include <array>',
            '#include <optional>',
            '#include <cstdint>',
            '',
            'namespace config {',
            '',
            f'// 编译期配置 - 零运行时开销',
            f'struct {self.struct_name} {{',
        ]
        
        def add_fields(d: Dict, prefix: str = ''):
            for key, value in d.items():
                full_key = f'{prefix}{key}' if prefix else key
                indent = '    ' if not prefix else '    '
                
                if isinstance(value, dict):
                    # Nested struct
                    nested_name = ''.join(word.capitalize() for word in key.split('_'))
                    lines.append(f'{indent}struct {nested_name} {{')
                    for k2, v2 in value.items():
                        cpp_type = self._get_cpp_type(v2, k2)
                        cpp_val = self._to_cpp_value(v2)
                        lines.append(f'{indent}    {cpp_type} {k2} = {cpp_val};')
                    lines.append(f'{indent}}};')
                    lines.append(f'{indent}static {nested_name} {key}{{}};')
                    lines.append('')
                else:
                    cpp_type = self._get_cpp_type(value, key)
                    cpp_val = self._to_cpp_value(value)
                    if isinstance(value, list):
                        # CTAD-style array declaration keeps the generated
                        # header concise while preserving the concrete type.
                        lines.append(f'{indent}constexpr auto {key} = {cpp_type}{cpp_val};')
                    else:
                        lines.append(f'{indent}{cpp_type} {key} = {cpp_val};')
        
        add_fields(self.config)
        
        lines.extend([
            '};',
            '',
            '// 类型安全访问器',
        ])
        
        # Generate accessor functions
        def add_accessors(d: Dict, prefix: str = ''):
            for key, value in d.items():
                full_key = f'{prefix}{key}' if prefix else key
                # Convert snake_case to camelCase
                parts = full_key.split('_')
                camel_key = parts[0] + ''.join(p.capitalize() for p in parts[1:])
                lines.append(f'constexpr auto get{camel_key.capitalize() if len(camel_key) > 1 else camel_key}() {{ return config.{self.struct_name}::{key}; }}')
        
        add_accessors(self.config)
        
        lines.extend([
            '',
            '} // namespace config',
        ])
        
        return '\n'.join(lines)


# ============================================================================
# CLI Interface
# ============================================================================

def main():
    parser = argparse.ArgumentParser(
        prog='compile-config',
        description='Compile-time configuration generator - YAML/JSON/TOML to C++',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Examples:
  compile-config config.yaml --output config.hpp
  compile-config settings.json --format json
  compile-config app.toml --struct-name AppConfig
  compile-config --validate config.yaml
        '''
    )
    parser.add_argument('config_file', type=Path,
                       help='Input configuration file (YAML/JSON/TOML)')
    parser.add_argument('--output', '-o', type=Path,
                       help='Output header file (default: stdout)')
    parser.add_argument('--struct-name', default='Config',
                       help='Name of the generated struct (default: Config)')
    parser.add_argument('--validate', action='store_true',
                       help='Validate syntax only, do not generate')
    parser.add_argument('--verbose', '-v', action='store_true',
                       help='Verbose output')
    parser.add_argument('--version', action='version', version=f'%(prog)s {__version__}')
    
    args = parser.parse_args()
    
    try:
        # Validate file exists
        if not args.config_file.exists():
            print(f"Error: File not found: {args.config_file}", file=sys.stderr)
            sys.exit(2)
        
        # Validate file type
        suffix = args.config_file.suffix.lower()
        valid_types = ('.yaml', '.yml', '.json', '.toml')
        if suffix not in valid_types:
            print(f"Error: Unsupported file type: {suffix}", file=sys.stderr)
            sys.exit(2)
        
        # Parse configuration
        content = args.config_file.read_text(encoding='utf-8')
        
        if suffix in ('.yaml', '.yml'):
            config = SimpleYAML.parse(content)
        elif suffix == '.json':
            config = SimpleYAML.parse_json(content)
        elif suffix == '.toml':
            config = SimpleYAML.parse_toml(content)
        else:
            raise ValueError(f"Unsupported format: {suffix}")
        
        if args.validate:
            print(f"✓ {args.config_file} syntax valid")
            sys.exit(0)
        
        # Generate header
        generator = CppHeaderGenerator(config, args.struct_name)
        output = generator.generate()
        
        if args.output:
            args.output.write_text(output, encoding='utf-8')
            print(f"Generated: {args.output}")
        else:
            print(output)
            
        sys.exit(0)
        
    except ValueError as e:
        print(f"Validation error: {e}", file=sys.stderr)
        sys.exit(3)
    except json.JSONDecodeError as e:
        print(f"JSON parse error: {e}", file=sys.stderr)
        sys.exit(3)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        if args.verbose if hasattr(args, 'verbose') else False:
            import traceback
            traceback.print_exc()
        sys.exit(4)


if __name__ == '__main__':
    main()