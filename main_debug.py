if __name__ == '__main__':
    # Apply patches before creating the OK instance
    from src.patches.dropdown_icon_patch import apply_patch
    apply_patch()

    from config import config
    from ok import OK

    config = config
    config['debug'] = True
    # config['click_screenshots_folder'] = "click_screenshots"  # debug用 点击后截图文件夹]
    ok = OK(config)
    ok.start()
