from libs import utils

def is_valid_sender(sender):
    if utils.is_ip(sender) or \
       utils.is_valid_amavisd_address(sender) in ['catchall',
                                                  'top_level_domain',
                                                  'domain', 'subdomain',
                                                  'email']:
        return True
    else:
        return False


def get_gl_base_setting(account, sender):
    return {
        'account': account,
        'priority': utils.get_account_priority(account),
        'sender': sender,
        'sender_priority': utils.get_account_priority(sender),
    }


def delete_setting(engine_iredapd, account, sender):
    try:
        # Delete existing record first.
        sql = """DELETE FROM greylisting
                  WHERE account=:account
                        AND sender=:sender
                """

        utils.execute_sql(engine_iredapd, sql, params={'account': account, 'sender': sender})

        return (True, )
    except Exception as e:
        return (False, str(e))


def enable_greylisting(engine_iredapd, account, sender):
    gl_setting = get_gl_base_setting(account=account, sender=sender)

    try:
        # Delete existing setting first.
        delete_setting(engine_iredapd=engine_iredapd, account=account, sender=sender)
        gl_setting['active'] = 1

        sql = """INSERT INTO greylisting (account, priority, sender, sender_priority, active)
                                  VALUES (:account, :priority, :sender, :sender_priority, :active)"""
        utils.execute_sql(engine_iredapd, sql, params=gl_setting)

        return (True, )
    except Exception as e:
        return (False, str(e))


def disable_greylisting(engine_iredapd, account, sender):
    gl_setting = get_gl_base_setting(account=account, sender=sender)
    gl_setting['active'] = 0

    try:
        # Delete existing setting first.
        delete_setting(engine_iredapd=engine_iredapd, account=account, sender=sender)

        sql = """INSERT INTO greylisting (account, priority, sender, sender_priority, active)
                                  VALUES (:account, :priority, :sender, :sender_priority, :active)"""
        utils.execute_sql(engine_iredapd, sql, params=gl_setting)

        return (True, )
    except Exception as e:
        return (False, str(e))


def add_whitelist_sender(engine_iredapd, account, sender, comment=None):
    if not is_valid_sender(sender):
        return (False, 'INVALID_SENDER')

    if utils.is_valid_amavisd_address(account) not in ['catchall', 'top_level_domain', 'domain', 'subdomain', 'email']:
        return (False, 'INVALID_ACCOUNT')

    comment = comment or ''

    try:
        sql = """INSERT INTO greylisting_whitelists (account, sender, comment)
                                             VALUES (:account, :sender, :comment)"""
        utils.execute_sql(engine_iredapd, sql, params={
            'account': account,
            'sender': sender,
            'comment': comment,
        })
    except Exception as e:
        error = str(e).lower()
        if 'duplicate key' in error or 'duplicate entry' in error:
            pass
        else:
            return (False, str(e))

    return (True, )


def add_whitelist_domain(engine_iredapd, domain):
    # Insert domain into sql table `iredapd.greylisting_whitelist_domains`
    if not utils.is_domain(domain):
        return (False, 'INVALID_DOMAIN')

    try:
        sql = """INSERT INTO greylisting_whitelist_domains (domain) VALUES (:domain)"""
        utils.execute_sql(engine_iredapd, sql, params={'domain': domain})
    except Exception as e:
        error = str(e).lower()
        if 'duplicate key' in error or 'duplicate entry' in error:
            pass
        else:
            return (False, str(e))

    return (True, )


def remove_whitelisted_domain(engine_iredapd, domain):
    # Insert domain into sql table `iredapd.greylisting_whitelist_domains`
    if not utils.is_domain(domain):
        return (False, 'INVALID_DOMAIN')

    try:
        sql = """DELETE FROM greylisting_whitelist_domains WHERE domain=:domain"""
        utils.execute_sql(engine_iredapd, sql, params={'domain': domain})

        sql = """DELETE FROM greylisting_whitelists WHERE COMMENT=:comment"""
        utils.execute_sql(engine_iredapd, sql, params={'comment': 'AUTO-UPDATE: ' + domain})
    except Exception as e:
        error = str(e).lower()
        if 'duplicate key' in error or 'duplicate entry' in error:
            pass
        else:
            return (False, str(e))

    return (True, )
