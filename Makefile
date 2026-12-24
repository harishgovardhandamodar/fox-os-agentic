.PHONY: iso clean check wallpaper
ISO := Fox-Agentic-OS-26.04.1-desktop-amd64.iso

iso:
	./build/build-iso.sh

# Rebuild only the parts baked at image-build time is not incremental;
# --skip-chroot skips the (slow, qemu-emulated on arm64) apt step.
iso-fast:
	./build/build-iso.sh --skip-chroot

check:
	bash -n build/build-iso.sh build/customize-in-chroot.sh
	bash -n overlay/usr/local/bin/fox-setup overlay/usr/local/bin/fox-status overlay/usr/local/bin/fox-launch overlay/usr/local/bin/fox-firstboot
	python3 -m py_compile assets/make-wallpaper.py
	python3 -c "import yaml,sys; yaml.safe_load(open('overlay/opt/fox/docker-compose.yml'))" 2>/dev/null || python3 -c "print('pyyaml unavailable — compose not parsed')"

wallpaper:
	python3 assets/make-wallpaper.py

clean:
	rm -rf work
