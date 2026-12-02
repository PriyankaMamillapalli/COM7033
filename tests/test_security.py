# Requires configured dedicated SQL Server test databases; no SQLite fallback.
import os
import pytest
pytestmark=pytest.mark.skipif(os.getenv('RUN_SQL_TESTS')!='1',reason='Opt in with dedicated SQL Server configuration')
def test_anonymous_and_csrf():
    from app import app
    with app.test_client() as c:
        assert c.get('/').status_code==302
        assert c.post('/login',data={'email':'test@example.invalid','password':'invalid'}).status_code==400
        assert c.get('/login').headers['X-Frame-Options']=='DENY'
def test_crypto():
    from app import enc,dec,ph,otp_mac
    value='synthetic confidential text'
    assert value not in enc(value)
    assert dec(enc(value))==value
    assert ph.verify(ph.hash(value),value)
    assert otp_mac('a','123456')!=otp_mac('b','123456')
