#!/usr/bin/env python3
"""Tests for compile-config parsers"""

import unittest
import tempfile
from pathlib import Path
from compile_config.yaml_parser import ConfigParser, CppHeaderGenerator


class TestConfigParser(unittest.TestCase):
    def test_parse_yaml(self):
        yaml_content = """
name: TestConfig
value: 42
enabled: true
"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
            f.write(yaml_content)
            f.flush()
            temp_path = Path(f.name)
        
        try:
            config = ConfigParser.parse(temp_path)
            self.assertEqual(config['name'], 'TestConfig')
            self.assertEqual(config['value'], 42)
            self.assertTrue(config['enabled'])
        finally:
            temp_path.unlink()
    
    def test_parse_json(self):
        json_content = '{"name": "Test", "count": 10}'
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            f.write(json_content)
            f.flush()
            temp_path = Path(f.name)
        
        try:
            config = ConfigParser.parse(temp_path)
            self.assertEqual(config['name'], 'Test')
            self.assertEqual(config['count'], 10)
        finally:
            temp_path.unlink()
    
    def test_parse_toml(self):
        toml_content = '''
[database]
host = "localhost"
port = 5432
'''
        with tempfile.NamedTemporaryFile(mode='w', suffix='.toml', delete=False) as f:
            f.write(toml_content)
            f.flush()
            temp_path = Path(f.name)
        
        try:
            config = ConfigParser.parse(temp_path)
            self.assertEqual(config['database']['host'], 'localhost')
            self.assertEqual(config['database']['port'], 5432)
        finally:
            temp_path.unlink()


class TestCppHeaderGenerator(unittest.TestCase):
    def test_generate_simple_config(self):
        config = {
            'name': 'TestApp',
            'version': 1,
            'debug': True
        }
        gen = CppHeaderGenerator(config, 'AppConfig')
        output = gen.generate()
        
        self.assertIn('struct AppConfig', output)
        self.assertIn('std::string_view name = "TestApp"', output)
        self.assertIn('int version = 1', output)
        self.assertIn('bool debug = true', output)
    
    def test_generate_nested_config(self):
        config = {
            'database': {
                'host': 'localhost',
                'port': 5432
            }
        }
        gen = CppHeaderGenerator(config, 'Config')
        output = gen.generate()
        
        self.assertIn('struct Database', output)
        self.assertIn('std::string_view host = "localhost"', output)
        self.assertIn('int port = 5432', output)
    
    def test_generate_array(self):
        config = {
            'features': ['diagnostics', 'can_fd', 'eeprom']
        }
        gen = CppHeaderGenerator(config, 'Config')
        output = gen.generate()
        
        self.assertIn('auto features', output)
        self.assertIn('diagnostics', output)


if __name__ == '__main__':
    unittest.main()