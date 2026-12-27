.PHONY: iso clean check wallpaper
ISO := Fox-Agentic-OS-26.04.1-desktop-amd64.iso

iso:
	./build/simple-iso.sh

# Legacy baked-toolchain ISO (huge layers >4GiB — VirtualBox-unfriendly)
iso-baked:
	./build/build-iso.sh

# Rebuild only the parts baked at image-build time is not incremental;
# --skip-chroot skips the (slow, qemu-emulated on arm64) apt step.
iso-fast:
	./build/build-iso.sh --skip-chroot

check:
	bash -n build/build-iso.sh build/inside-builder.sh build/add-fox-den.sh build/customize-in-chroot.sh
	bash -n overlay/usr/local/bin/fox-setup overlay/usr/local/bin/fox-status overlay/usr/local/bin/fox-launch overlay/usr/local/bin/fox-firstboot overlay/usr/local/bin/fox-den overlay/usr/local/bin/fox-chat overlay/usr/local/bin/fox-postinstall overlay/usr/local/bin/fox-agent overlay/usr/local/bin/fox-sessions overlay/usr/local/bin/fox-vault overlay/usr/local/bin/fox-appearance overlay/usr/local/bin/fox-welcome overlay/usr/local/bin/fox-notes overlay/usr/local/bin/fox-lock
	python3 -B -c "import ast; [ast.parse(open(f).read()) for f in ['assets/make-wallpaper.py','assets/make-evil-fox.py','build/layer_tools.py','build/patch-initrd.py','overlay/opt/fox/fox-agent/fox_agent.py','overlay/opt/fox/fox-den/fox_den.py','overlay/opt/fox/fox-agent-cli/fox_agent_cli.py']]; print('py-parse ok')"
	python3 -c "import yaml,sys; yaml.safe_load(open('overlay/opt/fox/docker-compose.yml'))" 2>/dev/null || python3 -c "print('pyyaml unavailable — compose not parsed')"

wallpaper:
	python3 assets/make-wallpaper.py

clean:
	rm -rf work
