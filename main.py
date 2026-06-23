if __name__ == '__main__':
    # Apply patches before creating the OK instance
    from src.patches.dropdown_icon_patch import apply_patch
    apply_patch()

    from config import config
    from ok import OK

    config = config
    ok = OK(config)
    ok.start()
